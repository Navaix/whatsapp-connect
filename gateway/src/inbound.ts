import { getContentType, type WAMessage, type WASocket } from 'baileys'
import type { Redis } from 'ioredis'
import type { Logger } from 'pino'
import { STREAMS, config } from './config.js'
import { archiveMedia } from './media.js'
import { isEnrolled } from './enrollment.js'

const MEDIA_TYPES = new Set([
  'imageMessage',
  'videoMessage',
  'audioMessage',
  'documentMessage',
  'stickerMessage'
])

const extractText = (msg: WAMessage): string | null => {
  const m = msg.message
  if (!m) return null
  return (
    m.conversation ??
    m.extendedTextMessage?.text ??
    (m.imageMessage?.caption || m.videoMessage?.caption || m.documentMessage?.caption) ??
    null
  )
}

// Normalize a group message into the wa:inbound envelope. Dumb pipe: no business logic.
export const handleUpsert = (sock: WASocket, redis: Redis, log: Logger) => {
  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    if (type !== 'notify' && type !== 'append') return
    for (const msg of messages) {
      const jid = msg.key.remoteJid
      if (!jid?.endsWith('@g.us')) continue // groups only
      if (!msg.message) continue
      if (msg.key.fromMe) continue // don't re-archive the bot's own digests/reminders

      const contentType = getContentType(msg.message) ?? 'unknown'
      let media = null
      // Only archive media for enrolled+consented groups (DPDP). Text still flows
      // so a not-yet-enrolled group's JID is discoverable from logs.
      if (MEDIA_TYPES.has(contentType) && isEnrolled(jid)) {
        media = await archiveMedia(msg, contentType, jid, log)
      }

      const envelope = {
        wa_msg_id: msg.key.id,
        number_id: config.numberId,
        group_jid: jid,
        sender_jid: msg.key.participant ?? jid,
        from_me: !!msg.key.fromMe,
        type: contentType,
        text: extractText(msg),
        media,
        quoted_wa_msg_id:
          (msg.message as any)?.extendedTextMessage?.contextInfo?.stanzaId ?? null,
        ts: Number(msg.messageTimestamp) * 1000,
        upsert_type: type,
        raw: JSON.stringify(msg)
      }

      await redis.xadd(STREAMS.inbound, '*', 'payload', JSON.stringify(envelope))
      log.debug({ msgId: msg.key.id, group: jid, type: contentType }, 'ingested')
    }
  })

  // Membership + group changes to wa:events
  sock.ev.on('group-participants.update', async ev => {
    await redis.xadd(
      STREAMS.events,
      '*',
      'payload',
      JSON.stringify({ kind: 'participants', number_id: config.numberId, ...ev, ts: Date.now() })
    )
  })

  sock.ev.on('messages.update', async updates => {
    for (const u of updates) {
      if (!u.key.remoteJid?.endsWith('@g.us')) continue
      await redis.xadd(
        STREAMS.events,
        '*',
        'payload',
        JSON.stringify({ kind: 'message_update', number_id: config.numberId, update: u, ts: Date.now() })
      )
    }
  })
}
