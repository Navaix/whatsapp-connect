import Fastify from 'fastify'
import QRCode from 'qrcode'
import type { Logger } from 'pino'
import { config } from './config.js'

export interface GatewayStatus {
  connection: 'connecting' | 'open' | 'close'
  lastEventAt: number | null
  qr: string | null
}

export const status: GatewayStatus = {
  connection: 'connecting',
  lastEventAt: null,
  qr: null
}

export const startHttp = async (log: Logger) => {
  const app = Fastify({ logger: false })

  app.get('/health', async () => ({
    connection: status.connection,
    last_event_at: status.lastEventAt,
    silent_for_ms: status.lastEventAt ? Date.now() - status.lastEventAt : null,
    number_id: config.numberId
  }))

  // Pairing QR — admin token required. Scan from the dedicated phone.
  app.get('/qr', async (req, reply) => {
    if (req.headers.authorization !== `Bearer ${config.adminToken}`) {
      return reply.code(401).send({ error: 'unauthorized' })
    }
    if (!status.qr) {
      return reply.code(404).send({ error: 'no QR pending (already paired or still connecting)' })
    }
    const png = await QRCode.toBuffer(status.qr, { width: 400 })
    return reply.type('image/png').send(png)
  })

  await app.listen({ port: config.port, host: '0.0.0.0' })
  log.info({ port: config.port }, 'http up')
}
