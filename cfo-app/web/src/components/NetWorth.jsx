import { useEffect, useState } from 'react'
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts'
import { api, money, moneyShort } from '../api.js'

const VIEWS = [
  { key: 'all', label: 'Total' },
  { key: 'personal', label: 'Personal' },
  { key: 'corporate', label: 'Corporate' },
]

export default function NetWorth() {
  const [view, setView] = useState('all')
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    setData(null); setErr(null)
    api.networth(view).then(setData).catch((e) => setErr(e.message))
  }, [view])

  const change = data?.change
  const fmtDate = (d) => new Date(d).toLocaleDateString('en-CA', { month: 'short', year: '2-digit' })

  return (
    <div className="section">
      <h2>Net Worth Over Time</h2>
      <div className="panel">
        <div className="nw-head">
          <div>
            <div className="muted" style={{ fontSize: 12 }}>
              {view === 'all' ? 'Family net worth' : `${view[0].toUpperCase()}${view.slice(1)} net worth`}
              {data?.latest_date ? ` · as of ${data.latest_date}` : ''}
            </div>
            <div className="nw-big">{change ? money(change.latest) : '—'}</div>
          </div>
          {change && (
            <div className={`nw-change ${change.abs >= 0 ? 'up' : 'down'}`}>
              {change.abs >= 0 ? '▲' : '▼'} {money(change.abs)}
              {change.pct != null && ` (${change.pct >= 0 ? '+' : ''}${change.pct}%)`} since {data.series[0].snapshot_date}
            </div>
          )}
          <div className="filters" style={{ marginLeft: 'auto' }}>
            {VIEWS.map((v) => (
              <button key={v.key} className={`ghost ${view === v.key ? 'active' : ''}`}
                      onClick={() => setView(v.key)}>{v.label}</button>
            ))}
          </div>
        </div>

        {err && <div className="error">Failed to load: {err}</div>}
        {!data && !err && <div className="loading">Loading…</div>}
        {data && (
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={data.series} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="nwFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#4f9da6" stopOpacity={0.5} />
                  <stop offset="100%" stopColor="#4f9da6" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#2c3848" vertical={false} />
              <XAxis dataKey="snapshot_date" tickFormatter={fmtDate} stroke="#8b98a8" fontSize={12} />
              <YAxis tickFormatter={moneyShort} stroke="#8b98a8" fontSize={12} width={56} />
              <Tooltip
                contentStyle={{ background: '#1a212b', border: '1px solid #2c3848', borderRadius: 8, color: '#e6edf3' }}
                formatter={(v) => [money(v), 'Net worth']}
                labelFormatter={(d) => new Date(d).toLocaleDateString('en-CA', { dateStyle: 'medium' })}
              />
              <Area type="monotone" dataKey="value" stroke="#6fb3bd" strokeWidth={2} fill="url(#nwFill)" />
            </AreaChart>
          </ResponsiveContainer>
        )}

        {data?.holdings && (
          <details className="holdings">
            <summary>Latest holdings ({data.latest_date})</summary>
            <div className="holdings-grid">
              {data.holdings.map((h, i) => (
                <div key={i} className={`hold ${h.line_type}`}>
                  <span className="hold-item">{h.item} <span className="muted">· {h.owner}</span></span>
                  <span className={h.line_type === 'asset' ? 'pos' : 'neg'}>
                    {h.line_type === 'liability' ? '−' : ''}{money(h.value)}
                  </span>
                </div>
              ))}
            </div>
          </details>
        )}
      </div>
    </div>
  )
}
