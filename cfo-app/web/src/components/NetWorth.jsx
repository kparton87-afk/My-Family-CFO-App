import { useEffect, useState } from 'react'
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts'
import { api, money, moneyShort } from '../api.js'

export default function NetWorth({ entities, entity, setEntity }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    setData(null); setErr(null)
    api.networth(entity).then(setData).catch((e) => setErr(e.message))
  }, [entity])

  const change = data?.change
  const fmtDate = (d) => new Date(d).toLocaleDateString('en-CA', { month: 'short', year: '2-digit' })

  return (
    <div className="section">
      <h2>Net Worth Over Time</h2>
      <div className="panel">
        <div className="nw-head">
          <div>
            <div className="muted" style={{ fontSize: 12 }}>Latest net worth</div>
            <div className="nw-big">{change ? money(change.latest) : '—'}</div>
          </div>
          {change && (
            <div className={`nw-change ${change.abs >= 0 ? 'up' : 'down'}`}>
              {change.abs >= 0 ? '▲' : '▼'} {money(change.abs)}
              {change.pct != null && ` (${change.pct >= 0 ? '+' : ''}${change.pct}%)`} since start
            </div>
          )}
          <div className="filters" style={{ marginLeft: 'auto' }}>
            <select value={entity} onChange={(e) => setEntity(e.target.value)}>
              <option value="all">All books</option>
              {entities.map((e) => (
                <option key={e.id} value={e.id}>{e.name}</option>
              ))}
            </select>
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
              <YAxis tickFormatter={moneyShort} stroke="#8b98a8" fontSize={12} width={60} />
              <Tooltip
                contentStyle={{ background: '#1a212b', border: '1px solid #2c3848', borderRadius: 8, color: '#e6edf3' }}
                formatter={(v, n) => [money(v), n]}
                labelFormatter={(d) => new Date(d).toLocaleDateString('en-CA', { month: 'long', year: 'numeric' })}
              />
              <Area type="monotone" dataKey="net_worth" name="Net worth" stroke="#6fb3bd" strokeWidth={2} fill="url(#nwFill)" />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  )
}
