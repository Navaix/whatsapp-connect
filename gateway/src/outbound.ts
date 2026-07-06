import type { WASocket } from 'baileys'
import { Redis } from 'ioredis'
import type { Logger } from 'pino'
import { STREAMS, config } from './config.js'
import { BehaviorEngine, sleep } from './behavior.js'

interface OutboundMsg {
  dedupe_key: string
  to_jid: string
  kind: 'group' | 'dm'
  text: string
  not_before?: number // epoch ms
}

const GROUP = 'gateway'
const DEDUPE_TTL = 7 * 86400

// Consume wa:outbound, send through behavior engine. At-least-once + dedupe = exactly-once sends.
// Single consumer for the process (see index.ts) → entries processed sequentially, no concurrent send.
// KNOWN LIMITATION (revisit Phase 2): COUNT 1 + in-loop sleep on not_before/hours/cap means one
// held message blocks the whole queue (head-of-line). Fine for Phase 1 (few sends); Phase 2
// reminders with future not_before need a scheduled/priority queue instead.
// KNOWN LIMITATION: reads with '>' only, no XAUTOCLAIM — a crash between send and xack strands the
// entry. Add pending-entry reclaim before relying on ARCHITECTURE §7 "no loss" guarantee.
export const runOutboundLoop = async (
  getSock: () => WASocket | null,
  redis: Redis,
  behavior: BehaviorEngine,
  log: Logger
) => {
  const consumer = `gw-${config.numberId.slice(0, 8)}`
  try {
    await redis.xgroup('CREATE', STREAMS.outbound, GROUP, '0', 'MKSTREAM')
  } catch {
    /* group exists */
  }

  // Blocking reads need a dedicated connection
  const blocking = redis.duplicate()

  for (;;) {
    // Don't pull entries while disconnected — leave them unread in the stream.
    const sock = getSock()
    if (!sock) {
      await sleep(2000)
      continue
    }

    const res = (await blocking.xreadgroup(
      'GROUP', GROUP, consumer,
      'COUNT', 1,
      'BLOCK', 10000,
      'STREAMS', STREAMS.outbound, '>'
    )) as [string, [string, string[]][]][] | null

    if (!res) continue
    const [, entries] = res[0]

    for (const [entryId, fields] of entries) {
      const msg: OutboundMsg = JSON.parse(fields[1])
      try {
        await sendHumanlike(sock, redis, behavior, msg, log)
        await redis.xack(STREAMS.outbound, GROUP, entryId)
      } catch (err) {
        log.error({ err, dedupe: msg.dedupe_key }, 'send failed, left pending for retry')
      }
    }
  }
}

const sendHumanlike = async (
  sock: WASocket,
  redis: Redis,
  behavior: BehaviorEngine,
  msg: OutboundMsg,
  log: Logger
) => {
  // Skip if already sent (redelivery after a crash post-send/pre-ack).
  const dedupeKey = `wa:sent:${msg.dedupe_key}`
  if (await redis.exists(dedupeKey)) {
    log.info({ dedupe: msg.dedupe_key }, 'duplicate outbound skipped')
    return
  }

  // Hold until scheduled time / activity hours / rate cap
  while (
    (msg.not_before && Date.now() < msg.not_before) ||
    !behavior.withinActivityHours() ||
    !(await behavior.tryAcquireSendSlot())
  ) {
    await sleep(60000)
  }

  await sleep(behavior.responseDelayMs(msg.text.length))
  await sock.sendPresenceUpdate('composing', msg.to_jid)
  await sleep(behavior.typingDurationMs(msg.text.length))
  await sock.sendPresenceUpdate('paused', msg.to_jid)
  await sock.sendMessage(msg.to_jid, { text: msg.text })
  // Claim dedupe AFTER the send — a crash during the wait above must not
  // block a legitimate retry (single consumer, so no double-send race).
  await redis.set(dedupeKey, '1', 'EX', DEDUPE_TTL)
  log.info({ to: msg.to_jid, kind: msg.kind }, 'sent')

  await sleep(behavior.interSendGapMs())
}
