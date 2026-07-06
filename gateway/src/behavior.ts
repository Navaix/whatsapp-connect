import { Redis } from 'ioredis'
import { config } from './config.js'

// Human-behavior engine: all outbound traffic passes through here.
// Delays, typing presence, activity hours, rate caps. ARCHITECTURE.md §2.1.

const HOUR = 3600
const DAY = 86400

export class BehaviorEngine {
  constructor(
    private redis: Redis,
    private warmup: boolean
  ) {}

  private parseHM(s: string): number {
    const [h, m] = s.split(':').map(Number)
    return h * 60 + m
  }

  withinActivityHours(now = new Date()): boolean {
    const mins = now.getHours() * 60 + now.getMinutes()
    return mins >= this.parseHM(config.behavior.hoursStart) && mins <= this.parseHM(config.behavior.hoursEnd)
  }

  // Jittered pre-send delay, scaled with message length (reading + typing time).
  responseDelayMs(textLength: number): number {
    const base = 5000 + Math.random() * 15000
    const typing = Math.min(textLength * 60, 20000)
    return base + typing * (0.7 + Math.random() * 0.6)
  }

  typingDurationMs(textLength: number): number {
    return Math.min(2000 + textLength * 50, 15000)
  }

  // Sliding caps in redis. Returns false when cap hit — caller re-queues.
  async tryAcquireSendSlot(): Promise<boolean> {
    const dayCap = this.warmup ? config.behavior.warmupMaxPerDay : config.behavior.maxPerDay
    const hourKey = `wa:cap:h:${config.numberId}`
    const dayKey = `wa:cap:d:${config.numberId}`
    const [h, d] = await Promise.all([this.redis.incr(hourKey), this.redis.incr(dayKey)])
    if (h === 1) await this.redis.expire(hourKey, HOUR)
    if (d === 1) await this.redis.expire(dayKey, DAY)
    if (h > config.behavior.maxPerHour || d > dayCap) {
      await Promise.all([this.redis.decr(hourKey), this.redis.decr(dayKey)])
      return false
    }
    return true
  }

  // Extra spacing between consecutive sends so reminders never burst.
  interSendGapMs(): number {
    return 30000 + Math.random() * 90000
  }
}

export const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))
