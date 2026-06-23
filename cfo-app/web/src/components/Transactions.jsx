import { useEffect, useState } from 'react'
import { api, money } from '../api.js'

export default function Transactions({ entity, category, onClearCat }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [q, setQ] = useState('')
  const [flaggedOnly, setFlaggedOnly] = useState(false)
  const [sort, setSort] = useState({ key: 'txn_date', dir: 'desc' })

  useEffect(() => {
    const t = setTimeout(() => {
      setData(null); setErr(null)
      api.transactions({ entity, category, q, flagged: flaggedOnly ? true : undefined, limit: 1000 })
        .then(setData).catch((e) => setErr(e.message))
    }, 180)
    return () => clearTimeout(t)
  }, [entity, category, q, flaggedOnly])

  const sorted = data?.transactions ? [...data.transactions].sort((a, b) => {
    const { key, dir } = sort
    const m = dir === 'asc' ? 1 : -1
    if (a[key] < b[key]) return -1 * m
    if (a[key] > b[key]) return 1 * m
    return 0
  }) : []

  const th = (key, label, cls = '') => (
    <th className={cls} onClick={() => setSort((s) => ({ key, dir: s.key === key && s.dir === 'asc' ? 'desc' : 'asc' }))}>
      {label}{sort.key === key ? (sort.dir === 'asc' ? ' ▲' : ' ▼') : ''}
    </th>
  )

  return (
    <div className="panel">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
        <h2 style={{ margin: 0 }}>Transactions {data && <span className="muted" style={{ fontWeight: 400 }}>· {data.total}</span>}</h2>
        <div className="filters">
          {category && <button className="ghost active" onClick={onClearCat}>category: {category} ✕</button>}
          <input type="text" placeholder="Search description / merchant…" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className={`ghost ${flaggedOnly ? 'active' : ''}`} onClick={() => setFlaggedOnly((f) => !f)}>
            Flagged only
          </button>
        </div>
      </div>

      {err && <div className="error">{err}</div>}
      {!data && !err && <div className="loading">Loading…</div>}
      {data && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {th('txn_date', 'Date')}
                {th('entity', 'Book')}
                {th('description', 'Description')}
                {th('category', 'Category')}
                {th('amount', 'Amount', 'amt')}
              </tr>
            </thead>
            <tbody>
              {sorted.map((t) => (
                <tr key={t.id} className={t.flagged ? 'flagged' : ''}>
                  <td>{t.txn_date}</td>
                  <td><span className="chip">{t.entity}</span></td>
                  <td>{t.merchant || t.description}
                    {t.flagged ? <span className="badge">review</span> : null}
                    <div className="muted" style={{ fontSize: 11 }}>{t.description}</div>
                  </td>
                  <td>{t.category}</td>
                  <td className={`amt ${t.amount >= 0 ? 'pos' : 'neg'}`}>{money(t.amount)}</td>
                </tr>
              ))}
              {sorted.length === 0 && <tr><td colSpan={5} className="muted" style={{ padding: 20 }}>No matching transactions.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
