import { useEffect, useState } from 'react'

interface Group {
  id: string
  name: string
  wa_group_jid: string
  is_active: boolean
}

export default function App() {
  const [groups, setGroups] = useState<Group[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/v1/groups')
      .then(r => r.json())
      .then(d => setGroups(d.groups))
      .catch(e => setError(String(e)))
  }, [])

  return (
    <main style={{ fontFamily: 'system-ui', maxWidth: 720, margin: '2rem auto', padding: '0 1rem' }}>
      <h1>whatsapp-connect</h1>
      <p>Phase 0 — group enrollment smoke view. Full dashboard lands Phase 1.</p>
      {error && <p style={{ color: 'crimson' }}>Backend unreachable: {error}</p>}
      <ul>
        {groups.map(g => (
          <li key={g.id}>
            {g.name} — <code>{g.wa_group_jid}</code> {g.is_active ? '' : '(inactive)'}
          </li>
        ))}
      </ul>
    </main>
  )
}
