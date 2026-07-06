import makeWASocket, { DisconnectReason, type WASocket } from 'baileys'
import type { Boom } from '@hapi/boom'
import { Redis } from 'ioredis'
import pino from 'pino'
import { config, STREAMS } from './config.js'
import { pool } from './db.js'
import { usePostgresAuthState } from './authState.js'
import { handleUpsert } from './inbound.js'
import { runOutboundLoop } from './outbound.js'
import { BehaviorEngine } from './behavior.js'
import { startHttp, status } from './http.js'
import { ensureBucket } from './media.js'
import { startEnrollmentCache } from './enrollment.js'

const log = pino({ level: process.env.LOG_LEVEL ?? 'info' })
const redis = new Redis(config.redisUrl)

// Live socket holder — reconnect swaps the socket, long-lived consumers
// (outbound loop, inbound handlers) read the current one from here.
const holder: { sock: WASocket | null } = { sock: null }

const isWarmup = async (): Promise<boolean> => {
  const { rows } = await pool.query('SELECT status FROM wa_numbers WHERE id = $1', [config.numberId])
  return rows[0]?.status === 'warming'
}

const publishEvent = (payload: object) =>
  redis.xadd(STREAMS.events, '*', 'payload', JSON.stringify({ number_id: config.numberId, ts: Date.now(), ...payload }))

// Creates/recreates the WhatsApp socket and its per-socket listeners.
// Called on startup and on every reconnect. Must NOT start new long-lived
// consumers — those are started once in main().
const connect = async () => {
  const { state, saveCreds } = await usePostgresAuthState(config.numberId)

  const sock = makeWASocket({
    auth: state,
    markOnlineOnConnect: true,
    syncFullHistory: false
  })
  holder.sock = sock

  sock.ev.on('creds.update', saveCreds)

  sock.ev.on('connection.update', async update => {
    const { connection, lastDisconnect, qr } = update
    if (qr) {
      status.qr = qr
      log.info('QR pending — scan via GET /qr')
    }
    if (connection === 'open') {
      status.connection = 'open'
      status.qr = null
      log.info('connection open')
      await publishEvent({ kind: 'session', state: 'open' })
    } else if (connection === 'close') {
      status.connection = 'close'
      holder.sock = null
      const code = (lastDisconnect?.error as Boom)?.output?.statusCode
      const loggedOut = code === DisconnectReason.loggedOut
      log.warn({ code, loggedOut }, 'connection closed')
      await publishEvent({ kind: 'session', state: 'close', code, logged_out: loggedOut })
      if (loggedOut) {
        // Ban or unlink — do NOT clear session automatically; runbook decision.
        log.fatal('logged out — manual intervention required (RISKS-AND-COMPLIANCE.md §5)')
        process.exit(1)
      }
      setTimeout(connect, 5000)
    }
  })

  sock.ev.on('messages.upsert', () => {
    status.lastEventAt = Date.now()
  })

  // Per-socket inbound listeners; harmless to re-add on each new socket.
  handleUpsert(sock, redis, log)
}

const main = async () => {
  await ensureBucket()
  await startEnrollmentCache()
  await startHttp(log)
  await connect()

  // Single outbound consumer for the process lifetime; reads the live socket
  // from holder so it survives reconnects without spawning duplicates.
  const behavior = new BehaviorEngine(redis, await isWarmup())
  runOutboundLoop(() => holder.sock, redis, behavior, log).catch(err => {
    log.fatal({ err }, 'outbound loop crashed')
    process.exit(1)
  })
}

main().catch(err => {
  log.fatal({ err }, 'gateway failed to start')
  process.exit(1)
})
