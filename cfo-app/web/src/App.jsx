import { useEffect, useState } from 'react'
import { api } from './api.js'
import NetWorth from './components/NetWorth.jsx'
import EntityCards from './components/EntityCards.jsx'
import Categories from './components/Categories.jsx'
import Transactions from './components/Transactions.jsx'
import AskBox from './components/AskBox.jsx'

export default function App() {
  const [entities, setEntities] = useState([])
  const [entity, setEntity] = useState('all')   // shared book filter
  const [category, setCategory] = useState(null) // shared category filter
  const [down, setDown] = useState(false)

  useEffect(() => {
    api.entities().then(setEntities).catch(() => setDown(true))
  }, [])

  return (
    <div className="app">
      <header className="top">
        <div>
          <h1>Family CFO</h1>
          <div className="sub">Income · expenses · net worth across four books</div>
        </div>
        <div className="sub">{new Date().toLocaleDateString('en-CA', { dateStyle: 'long' })}</div>
      </header>

      <div className="banner">
        Demo data — seeded by <code>data/generate_seed.py</code>. Replace the CSVs in
        <code> data/</code> (or run the ingestion pipeline on real RBC statements) to load real numbers.
      </div>

      {down && (
        <div className="error">
          Can't reach the API. Start it with <code>uvicorn ingestion.api:app --port 8000</code> and
          make sure <code>db/cfo.db</code> exists (<code>python db/init_db.py</code>).
        </div>
      )}

      <NetWorth entities={entities} entity={entity} setEntity={(v) => { setEntity(v); setCategory(null) }} />

      <EntityCards selected={entity} onSelect={(v) => { setEntity(v); setCategory(null) }} />

      <div className="section">
        <h2>Spending & Transactions</h2>
        <div className="grid-2">
          <Categories entity={entity} activeCat={category} onPickCat={setCategory} />
          <Transactions entity={entity} category={category} onClearCat={() => setCategory(null)} />
        </div>
      </div>

      <AskBox />
    </div>
  )
}
