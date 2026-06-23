import { useState } from 'react'
import { api } from '../api.js'

const EXAMPLES = [
  'What is our family net worth and how has it changed?',
  'Where is spending misaligned with our values?',
  'How much is Need vs Want?',
  'What are the biggest spending categories?',
]

export default function AskBox() {
  const [q, setQ] = useState('')
  const [resp, setResp] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState(null)

  const submit = async (question) => {
    const text = question ?? q
    if (!text.trim()) return
    setQ(text); setLoading(true); setErr(null); setResp(null)
    try {
      setResp(await api.ask(text))
    } catch (e) {
      setErr(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="section">
      <h2>Ask</h2>
      <div className="panel">
        <div className="ask-row">
          <input type="text" placeholder="Ask anything about the books…"
                 value={q} onChange={(e) => setQ(e.target.value)}
                 onKeyDown={(e) => e.key === 'Enter' && submit()} />
          <button onClick={() => submit()} disabled={loading}>{loading ? 'Thinking…' : 'Ask'}</button>
        </div>
        <div className="ask-examples">
          {EXAMPLES.map((ex) => <span key={ex} onClick={() => submit(ex)}>{ex}</span>)}
        </div>
        {err && <div className="error">{err}</div>}
        {resp && (
          <>
            <div className="ask-answer">{resp.answer}</div>
            <div className="ask-mode">answered via: {resp.mode}</div>
          </>
        )}
      </div>
    </div>
  )
}
