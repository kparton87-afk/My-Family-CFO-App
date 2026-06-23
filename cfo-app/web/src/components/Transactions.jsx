import { useEffect, useState } from 'react'
import { api, money, TAG_COLOR } from '../api.js'

export default function Transactions({ entity, category, valuesTag, onClearCat, onClearTag }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [q, setQ] = useState('')
  const [flaggedOnly, setFlaggedOnly] = useState(false)
  const [sort, setSort] = useState({ key: 'txn_date', dir: 'desc' })

  useEffect(() => {
    const t = setTimeout(() => {
      setData(null); setErr(null)
      api.transactions({
        entity, category, values_tag: valuesTag, q,
        flagged: flaggedOnly ? true : undefined, limit: 1000,
      }).then(setData).catch((e) => setErr(e.message))
    }, 180)
    return () => clearTimeout(t)
  }, [entity, category, valuesTag, q, flaggedOnly])

  const sorted = data?.transactions ? [...data.transactions].sort((a, b) => {
    const { key, dir } = sort
    const m = dir === 'asc' ? 1 : -1
    const av = a[key] ?? '', bv = b[key] ?? ''
    if (av < bv) return -1 * m
    if (av > bv) return 1 * m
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
          {valuesTag && <button className="ghost active" onClick={onClearTag}>values: {valuesTag} ✕</button>}
          <input type="text" placeholder="Search description / merchant…" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className={`ghost ${flaggedOnly ? 'active' : ''}`} onClick={() => setFlaggedOnly((f) => !f)}>
            Needs review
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
                {th('entity_name', 'Book')}
                {th('merchant', 'Merchant')}
                {th('category', 'Category')}
                {th('values_tag', 'Values')}
                {th('amount', 'Amount', 'amt')}
              </tr>
            </thead>
            <tbody>
              {sorted.map((t) => (
                <tr key={t.txn_id} className={t.flagged ? 'flagged' : ''}>
                  <td>{t.txn_date}</td>
                  <td><span className="chip">{t.entity}</span></td>
                  <td>{t.merchant || t.description_raw}
                    <div className="muted" style={{ fontSize: 11 }}>{t.description_raw}{t.subcategory ? ` · ${t.subcategory}` : ''}</div>
                  </td>
                  <td>{t.category}</td>
                  <td>{t.values_tag
                    ? <span className="tag" style={{ color: TAG_COLOR[t.values_tag], borderColor: TAG_COLOR[t.values_tag] }}>{t.values_tag}</span>
                    : <span className="muted">—</span>}</td>
                  <td className={`amt ${t.amount >= 0 ? 'pos' : 'neg'}`}>{money(t.amount)}</td>
                </tr>
              ))}
              {sorted.length === 0 && <tr><td colSpan={6} className="muted" style={{ padding: 20 }}>No matching transactions.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
