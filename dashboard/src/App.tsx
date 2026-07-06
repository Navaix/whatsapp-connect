import { useEffect, useState } from 'react'

interface Group {
  id: string
  name: string
  wa_group_jid: string
  is_active: boolean
  consent_posted_at: string | null
}

interface Digest {
  digest_date: string
  content_md: string
  message_count: number
}

interface Message {
  wa_msg_id: string
  sender: string
  type: string
  text: string | null
  sent_at: string
  is_deleted: boolean
}

const panel: React.CSSProperties = { border: '1px solid #ddd', borderRadius: 8, padding: '1rem', marginBottom: '1rem' }

export default function App() {
  const [groups, setGroups] = useState<Group[]>([])
  const [selected, setSelected] = useState<Group | null>(null)
  const [digests, setDigests] = useState<Digest[]>([])
  const [messages, setMessages] = useState<Message[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/v1/groups')
      .then(r => r.json())
      .then(d => setGroups(d.groups))
      .catch(e => setError(String(e)))
  }, [])

  useEffect(() => {
    if (!selected) return
    fetch(`/api/v1/groups/${selected.id}/digests`).then(r => r.json()).then(d => setDigests(d.digests)).catch(() => {})
    fetch(`/api/v1/groups/${selected.id}/messages?limit=50`).then(r => r.json()).then(d => setMessages(d.messages)).catch(() => {})
  }, [selected])

  return (
    <main style={{ fontFamily: 'system-ui', maxWidth: 820, margin: '2rem auto', padding: '0 1rem' }}>
      <h1>whatsapp-connect</h1>
      <p style={{ color: '#666' }}>Phase 1 — group memory: timeline + daily digests.</p>
      {error && <p style={{ color: 'crimson' }}>Backend unreachable: {error}</p>}

      <div style={panel}>
        <strong>Groups</strong>
        <ul style={{ listStyle: 'none', padding: 0 }}>
          {groups.map(g => (
            <li key={g.id} style={{ padding: '4px 0' }}>
              <button onClick={() => setSelected(g)} style={{ cursor: 'pointer', fontWeight: selected?.id === g.id ? 700 : 400 }}>
                {g.name}
              </button>{' '}
              <code style={{ fontSize: 12, color: '#888' }}>{g.wa_group_jid}</code>
              {!g.consent_posted_at && <span style={{ color: '#c60', fontSize: 12 }}> · consent pending</span>}
              {!g.is_active && <span style={{ color: '#999' }}> (inactive)</span>}
            </li>
          ))}
        </ul>
      </div>

      {selected && (
        <>
          <div style={panel}>
            <strong>Digests — {selected.name}</strong>
            {digests.length === 0 && <p style={{ color: '#999' }}>No digests yet.</p>}
            {digests.map(d => (
              <details key={d.digest_date} style={{ marginTop: 8 }}>
                <summary>{d.digest_date} · {d.message_count} messages</summary>
                <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '8px 0' }}>{d.content_md}</pre>
              </details>
            ))}
          </div>

          <div style={panel}>
            <strong>Recent messages</strong>
            <ul style={{ listStyle: 'none', padding: 0, maxHeight: 360, overflowY: 'auto' }}>
              {messages.map(m => (
                <li key={m.wa_msg_id} style={{ padding: '3px 0', opacity: m.is_deleted ? 0.5 : 1 }}>
                  <b>{m.sender}:</b>{' '}
                  {m.is_deleted ? <i>[deleted]</i> : m.text ?? <i>[{m.type.replace('Message', '')}]</i>}
                </li>
              ))}
            </ul>
          </div>
        </>
      )}
    </main>
  )
}
