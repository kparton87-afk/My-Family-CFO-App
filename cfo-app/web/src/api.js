// Single place that knows where the API lives.
const BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

async function get(path, params = {}) {
  const url = new URL(BASE + path)
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v)
  })
  const res = await fetch(url)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export const api = {
  entities: () => get('/api/entities'),
  summary: () => get('/api/summary'),
  networth: (view) => get('/api/networth', { view }),
  categories: (entity) => get('/api/categories', { entity }),
  alignment: (entity) => get('/api/alignment', { entity }),
  transactions: (params) => get('/api/transactions', params),
  ask: async (question) => {
    const res = await fetch(BASE + '/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
    return res.json()
  },
}

export const money = (n) =>
  (n < 0 ? '-' : '') +
  '$' +
  Math.abs(Number(n || 0)).toLocaleString('en-CA', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })

export const moneyShort = (n) => {
  const a = Math.abs(Number(n || 0))
  if (a >= 1_000_000) return `${n < 0 ? '-' : ''}$${(a / 1_000_000).toFixed(2)}M`
  if (a >= 1_000) return `${n < 0 ? '-' : ''}$${(a / 1_000).toFixed(0)}k`
  return money(n)
}

// Color for a values-alignment tag.
export const TAG_COLOR = {
  Aligned: '#4caf7d',
  Review: '#d9a93a',
  Misaligned: '#e06b6b',
  Untagged: '#6b7785',
}
