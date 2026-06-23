import { useEffect, useState } from 'react'
import { api, money } from '../api.js'

export default function EntityCards({ selected, onSelect }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    api.summary().then(setData).catch((e) => setErr(e.message))
  }, [])

  if (err) return <div className="section"><div className="error">Failed to load summary: {err}</div></div>
  if (!data) return <div className="section"><div className="loading">Loading books…</div></div>

  return (
    <div className="section">
      <h2>Books</h2>
      <div className="cards">
        {data.books.map((b) => {
          const active = String(selected) === String(b.entity_id)
          return (
            <div key={b.entity_id}
                 className={`card ${active ? 'active' : ''}`}
                 onClick={() => onSelect(active ? 'all' : String(b.entity_id))}>
              <div className="name">{b.entity_name}</div>
              <div className="kind">{b.kind}</div>
              <div className="row"><span className="lbl">Income</span><span className="pos">{money(b.income)}</span></div>
              <div className="row"><span className="lbl">Expenses</span><span className="neg">{money(b.expenses)}</span></div>
              <div className="row"><span className="lbl">Net</span>
                <span className={b.net >= 0 ? 'pos' : 'neg'}>{money(b.net)}</span></div>
              <div className="row nw"><span className="lbl">Net worth</span>
                <span>{money(b.net_worth)}</span></div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
