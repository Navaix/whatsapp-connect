import { pool } from './db.js'
import { config } from './config.js'

// Cache of enrolled+active group JIDs for this number. Refreshed periodically.
// Media is archived ONLY for enrolled groups — DPDP "designated groups only"
// (RISKS-AND-COMPLIANCE.md §3.4). Text envelopes still flow so admins can
// discover a group's JID from logs before enrolling it.

let enrolled = new Set<string>()

const refresh = async (): Promise<void> => {
  const { rows } = await pool.query(
    'SELECT wa_group_jid FROM groups WHERE number_id = $1 AND is_active = true',
    [config.numberId]
  )
  enrolled = new Set(rows.map(r => r.wa_group_jid))
}

export const isEnrolled = (jid: string): boolean => enrolled.has(jid)

export const startEnrollmentCache = async (): Promise<void> => {
  await refresh()
  setInterval(() => {
    refresh().catch(() => {})
  }, 60000)
}
