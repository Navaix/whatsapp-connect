import {
  initAuthCreds,
  BufferJSON,
  proto,
  type AuthenticationState,
  type AuthenticationCreds,
  type SignalDataTypeMap
} from 'baileys'
import { pool } from './db.js'

// Baileys auth state backed by wa_sessions (number_id, key, value jsonb).
// Container stays disposable; session survives redeploys. See ARCHITECTURE.md §2.1.

const read = async (numberId: string, key: string): Promise<any | null> => {
  const { rows } = await pool.query(
    'SELECT value FROM wa_sessions WHERE number_id = $1 AND key = $2',
    [numberId, key]
  )
  if (!rows[0]) return null
  return JSON.parse(JSON.stringify(rows[0].value), BufferJSON.reviver)
}

const write = async (numberId: string, key: string, value: any): Promise<void> => {
  const json = JSON.parse(JSON.stringify(value, BufferJSON.replacer))
  await pool.query(
    `INSERT INTO wa_sessions (number_id, key, value, updated_at) VALUES ($1, $2, $3, now())
     ON CONFLICT (number_id, key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()`,
    [numberId, key, json]
  )
}

const remove = async (numberId: string, key: string): Promise<void> => {
  await pool.query('DELETE FROM wa_sessions WHERE number_id = $1 AND key = $2', [numberId, key])
}

export const usePostgresAuthState = async (
  numberId: string
): Promise<{ state: AuthenticationState; saveCreds: () => Promise<void> }> => {
  const creds: AuthenticationCreds = (await read(numberId, 'creds')) ?? initAuthCreds()

  return {
    state: {
      creds,
      keys: {
        get: async <T extends keyof SignalDataTypeMap>(type: T, ids: string[]) => {
          const data: { [id: string]: SignalDataTypeMap[T] } = {}
          await Promise.all(
            ids.map(async id => {
              let value = await read(numberId, `${type}-${id}`)
              if (type === 'app-state-sync-key' && value) {
                value = proto.Message.AppStateSyncKeyData.fromObject(value)
              }
              if (value) data[id] = value
            })
          )
          return data
        },
        set: async data => {
          const tasks: Promise<void>[] = []
          for (const category in data) {
            const entries = data[category as keyof SignalDataTypeMap]!
            for (const id in entries) {
              const value = entries[id]
              const key = `${category}-${id}`
              tasks.push(value ? write(numberId, key, value) : remove(numberId, key))
            }
          }
          await Promise.all(tasks)
        }
      }
    },
    saveCreds: () => write(numberId, 'creds', creds)
  }
}
