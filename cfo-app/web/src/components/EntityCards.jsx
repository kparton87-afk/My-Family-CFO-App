import { useEffect, useState } from 'react'
import { api, money, TAG_COLOR } from '../api.js'

function AlignmentBar({ mix }) {
  const order = ['Aligned', 'Review', 'Misaligned', 'Untagged']
  const total = Object.values(mix).reduce((a, b) => a + b, 0) || 1
  return (
    <div className="align-bar" title="Spending by values alignment">
      {order.filter((k) => mix[k]).map((k) => (
        <span key={k} style={{ width: `${(mix[k] / total) * 100}%`, background: TAG_COLOR[k] }} />
      ))}
    </div>
  )
}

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
      <h2>Books · {data.totals.period_start} → {data.totals.period_end}</h2>
      <div className="cards">
        {data.books.map((b) => {
          const active = selected === b.entity_code
          return (
            <div key={b.entity_code}
                 className={`card ${active ? 'active' : ''}`}
                 onClick={() => onSelect(active ? 'all' : b.entity_code)}>
              <div className="name">{b.entity_name}</div>
              <div className="kind">{b.kind}</div>
              <div className="row"><span className="lbl">Income</span><span className="pos">{money(b.income)}</span></div>
              <div className="row"><span className="lbl">Expenses</span><span className="neg">{money(b.expenses)}</span></div>
              <div className="row"><span className="lbl">Net</span>
                <span className={b.net >= 0 ? 'pos' : 'neg'}>{money(b.net)}</span></div>
              <div className="nw">
                <div className="lbl" style={{ fontSize: 11, marginBottom: 4 }}>Values alignment</div>
                <AlignmentBar mix={b.alignment} />
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
