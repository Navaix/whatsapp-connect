const required = (name: string): string => {
  const v = process.env[name]
  if (!v) throw new Error(`Missing env var ${name}`)
  return v
}

export const config = {
  databaseUrl: required('DATABASE_URL'),
  redisUrl: required('REDIS_URL'),
  numberId: required('WA_NUMBER_ID'),
  port: parseInt(process.env.GATEWAY_PORT ?? '8090', 10),
  adminToken: required('GATEWAY_ADMIN_TOKEN'),
  minio: {
    endPoint: required('MINIO_ENDPOINT').split(':')[0],
    port: parseInt(required('MINIO_ENDPOINT').split(':')[1] ?? '9000', 10),
    accessKey: required('MINIO_ACCESS_KEY'),
    secretKey: required('MINIO_SECRET_KEY'),
    bucket: process.env.MINIO_BUCKET ?? 'wa-media',
    useSSL: process.env.MINIO_USE_SSL === 'true'
  },
  behavior: {
    hoursStart: process.env.ACTIVITY_HOURS_START ?? '08:00',
    hoursEnd: process.env.ACTIVITY_HOURS_END ?? '21:00',
    maxPerHour: parseInt(process.env.MAX_SENDS_PER_HOUR ?? '20', 10),
    maxPerDay: parseInt(process.env.MAX_SENDS_PER_DAY ?? '100', 10),
    warmupMaxPerDay: parseInt(process.env.WARMUP_MAX_SENDS_PER_DAY ?? '10', 10)
  }
} as const

export const STREAMS = {
  inbound: 'wa:inbound',
  outbound: 'wa:outbound',
  events: 'wa:events'
} as const
