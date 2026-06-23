import { useEffect, useState } from 'react'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { api, money, TAG_COLOR } from '../api.js'

function Donut({ data, colorFor, title, onSlice, active }) {
  const total = data.reduce((a, d) => a + d.total, 0)
  return (
    <div>
      <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>{title}</div>
      <ResponsiveContainer width="100%" height={170}>
        <PieChart>
          <Pie data={data} dataKey="total" nameKey="label" innerRadius={45} outerRadius={70}
               paddingAngle={2} stroke="none"
               onClick={(s) => onSlice && onSlice(active === s.label ? null : s.label)}>
            {data.map((d) => (
              <Cell key={d.label} cursor={onSlice ? 'pointer' : 'default'}
                    fill={colorFor(d.label)}
                    opacity={active && active !== d.label ? 0.35 : 1} />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{ background: '#1a212b', border: '1px solid #2c3848', borderRadius: 8, color: '#e6edf3' }}
            formatter={(v, n) => [`${money(v)} (${((v / total) * 100).toFixed(0)}%)`, n]} />
        </PieChart>
      </ResponsiveContainer>
      <div className="legend">
        {data.map((d) => (
          <span key={d.label} className="leg" onClick={() => onSlice && onSlice(active === d.label ? null : d.label)}>
            <i style={{ background: colorFor(d.label) }} />{d.label} {money(d.total)}
          </span>
        ))}
      </div>
    </div>
  )
}

export default function Alignment({ entity, onPickTag, activeTag }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    setData(null); setErr(null)
    api.alignment(entity).then(setData).catch((e) => setErr(e.message))
  }, [entity])

  const NW_COLOR = { Need: '#4f9da6', Want: '#9b8bd1', 'n/a': '#6b7785' }

  return (
    <div className="section">
      <h2>Values Alignment</h2>
      <div className="panel">
        {err && <div className="error">{err}</div>}
        {!data && !err && <div className="loading">Loading…</div>}
        {data && (
          <div className="align-grid">
            <Donut title="By values tag (click to filter)"
                   data={data.by_values.map((v) => ({ ...v, label: v.values_tag }))}
                   colorFor={(l) => TAG_COLOR[l] || '#6b7785'}
                   onSlice={onPickTag} active={activeTag} />
            <Donut title="Need vs Want"
                   data={data.by_need_want.map((v) => ({ ...v, label: v.essential }))}
                   colorFor={(l) => NW_COLOR[l] || '#6b7785'} />
            <div className="flagged-list">
              <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                Biggest Review / Misaligned items
              </div>
              <div className="flagged-scroll">
                {data.flagged.map((f) => (
                  <div key={f.txn_id} className="flag-row">
                    <span className="dot" style={{ background: TAG_COLOR[f.values_tag] }} />
                    <span className="fl-merchant">{f.merchant}
                      <span className="muted" style={{ fontSize: 11 }}> · {f.category}{f.notes ? ` — ${f.notes}` : ''}</span>
                    </span>
                    <span className="neg">{money(f.amount)}</span>
                  </div>
                ))}
                {data.flagged.length === 0 && <div className="muted">Nothing flagged. 🎉</div>}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
