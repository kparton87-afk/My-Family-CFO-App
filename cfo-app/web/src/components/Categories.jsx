import { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell,
} from 'recharts'
import { api, money, moneyShort } from '../api.js'

const PALETTE = ['#4f9da6', '#6fb3bd', '#7e9bd1', '#9b8bd1', '#c98bb8',
  '#d18b8b', '#d1a98b', '#c9c98b', '#8bd1a0', '#8bc9d1']

export default function Categories({ entity, activeCat, onPickCat }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    setData(null); setErr(null)
    api.categories(entity).then(setData).catch((e) => setErr(e.message))
  }, [entity])

  return (
    <div className="panel">
      <h2 style={{ marginTop: 0 }}>Spending by Category</h2>
      {err && <div className="error">{err}</div>}
      {!data && !err && <div className="loading">Loading…</div>}
      {data && data.length === 0 && <div className="muted">No expenses in range.</div>}
      {data && data.length > 0 && (
        <ResponsiveContainer width="100%" height={Math.max(220, data.length * 26)}>
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }}>
            <XAxis type="number" tickFormatter={moneyShort} stroke="#8b98a8" fontSize={11} />
            <YAxis type="category" dataKey="category" width={150} stroke="#8b98a8" fontSize={11.5} />
            <Tooltip
              cursor={{ fill: 'rgba(255,255,255,0.04)' }}
              contentStyle={{ background: '#1a212b', border: '1px solid #2c3848', borderRadius: 8, color: '#e6edf3' }}
              formatter={(v, _n, p) => [`${money(v)} · ${p.payload.count} txns`, 'Spent']}
            />
            <Bar dataKey="total" radius={[0, 4, 4, 0]} onClick={(d) => onPickCat(activeCat === d.category ? null : d.category)} cursor="pointer">
              {data.map((d, i) => (
                <Cell key={d.category}
                      fill={activeCat && activeCat !== d.category ? '#3a4756' : PALETTE[i % PALETTE.length]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
