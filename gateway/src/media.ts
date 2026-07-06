import { Client } from 'minio'
import { downloadMediaMessage, type WAMessage } from 'baileys'
import { createHash } from 'crypto'
import type { Logger } from 'pino'
import { config } from './config.js'

const minio = new Client({
  endPoint: config.minio.endPoint,
  port: config.minio.port,
  useSSL: config.minio.useSSL,
  accessKey: config.minio.accessKey,
  secretKey: config.minio.secretKey
})

export const ensureBucket = async () => {
  if (!(await minio.bucketExists(config.minio.bucket))) {
    await minio.makeBucket(config.minio.bucket)
  }
}

const EXT: Record<string, string> = {
  imageMessage: 'jpg',
  videoMessage: 'mp4',
  audioMessage: 'ogg',
  documentMessage: 'bin',
  stickerMessage: 'webp'
}

export interface StoredMedia {
  objectKey: string
  mimeType: string
  sizeBytes: number
  sha256: string
}

// Download from WhatsApp, upload to MinIO. Key: {group}/{yyyy-mm}/{waMsgId}.{ext}
export const archiveMedia = async (
  msg: WAMessage,
  contentType: string,
  groupJid: string,
  log: Logger
): Promise<StoredMedia | null> => {
  try {
    const buffer = (await downloadMediaMessage(msg, 'buffer', {})) as Buffer
    const inner = (msg.message as any)?.[contentType]
    const mimeType: string = inner?.mimetype ?? 'application/octet-stream'
    const ext = inner?.fileName?.split('.').pop() ?? EXT[contentType] ?? 'bin'
    const ym = new Date().toISOString().slice(0, 7)
    const objectKey = `${groupJid}/${ym}/${msg.key.id}.${ext}`
    await minio.putObject(config.minio.bucket, objectKey, buffer, buffer.length, {
      'Content-Type': mimeType
    })
    return {
      objectKey,
      mimeType,
      sizeBytes: buffer.length,
      sha256: createHash('sha256').update(buffer).digest('hex')
    }
  } catch (err) {
    log.error({ err, msgId: msg.key.id }, 'media archive failed')
    return null
  }
}
