import { useEffect, useState } from 'react'
import { api } from './api.js'
import NetWorth from './components/NetWorth.jsx'
import EntityCards from './components/EntityCards.jsx'
import Alignment from './components/Alignment.jsx'
import Categories from './components/Categories.jsx'
import Transactions from './components/Transactions.jsx'
import AskBox from './components/AskBox.jsx'

export default function App() {
  const [entity, setEntity] = useState('all')     // shared book filter (entity_code | 'all')
  const [category, setCategory] = useState(null)   // shared category filter
  const [valuesTag, setValuesTag] = useState(null) // shared values-alignment filter
  const [down, setDown] = useState(false)

  useEffect(() => {
    api.entities().catch(() => setDown(true))
  }, [])

  const pickBook = (v) => { setEntity(v); setCategory(null); setValuesTag(null) }

  return (
    <div className="app">
      <header className="top">
        <div>
          <h1>Family CFO</h1>
          <div className="sub">Income · expenses · net worth · values alignment across the books</div>
        </div>
        <div className="sub">{new Date().toLocaleDateString('en-CA', { dateStyle: 'long' })}</div>
      </header>

      {down && (
        <div className="error">
          Can't reach the API. Start it with <code>uvicorn ingestion.api:app --port 8000</code> and
          make sure <code>db/cfo.db</code> exists (<code>python db/init_db.py</code>).
        </div>
      )}

      <NetWorth />

      <EntityCards selected={entity} onSelect={pickBook} />

      <Alignment entity={entity} activeTag={valuesTag}
                 onPickTag={(t) => { setValuesTag(t); setCategory(null) }} />

      <div className="section">
        <h2>Spending & Transactions{entity !== 'all' ? ' · filtered to selected book' : ''}</h2>
        <div className="grid-2">
          <Categories entity={entity} activeCat={category} onPickCat={(c) => { setCategory(c); setValuesTag(null) }} />
          <Transactions entity={entity} category={category} valuesTag={valuesTag}
                        onClearCat={() => setCategory(null)} onClearTag={() => setValuesTag(null)} />
        </div>
      </div>

      <AskBox />
    </div>
  )
}
