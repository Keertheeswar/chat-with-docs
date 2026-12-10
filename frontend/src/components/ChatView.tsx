import { useEffect, useRef, useState } from 'react'
import type { Conversation, Doc, Message, UISettings } from '../types'
import { AnswerText } from './AnswerText'
import { ms, when } from '../format'

interface Props {
  conversation: Conversation | null
  messages: Message[]
  busy: boolean
  settings: UISettings
  documents: Doc[]
  selectedMessageId: string | null
  onAsk: (question: string) => void
  onStop: () => void
  onSelectMessage: (id: string, citeN?: number) => void
  onFeedback: (id: string, feedback: number | null) => void
  onSettings: (update: (s: UISettings) => UISettings) => void
  onNewChat: () => void
}

const EXAMPLES = [
  'How many days of leave accrue per month, and what is the cap?',
  'What is the hotel limit per night for a trip to Chennai?',
  'Which product has the longest warranty?',
  'What is the policy on bringing pets to the office?',
]

export function ChatView(p: Props) {
  const [draft, setDraft] = useState('')
  const bottom = useRef<HTMLDivElement>(null)
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' })
  }, [p.messages])

  const categories = Array.from(new Set(p.documents.map((d) => d.metadata.category).filter((c): c is string => !!c)))
  const tags = Array.from(new Set(p.documents.flatMap((d) => d.metadata.tags ?? [])))
  const f = p.settings.retrieval.filters

  function send(question: string) {
    if (!question.trim() || p.busy) return
    setDraft('')
    p.onAsk(question.trim())
  }

  if (!p.conversation) {
    return (
      <div className="empty">
        <h3>Ask your documents</h3>
        <div>Start a chat to ask questions; every answer cites the passages it came from.</div>
        <button className="btn primary" onClick={p.onNewChat}>New chat</button>
      </div>
    )
  }

  return (
    <div className="chat">
      <div className="messages">
        <div className="messages-inner">
          {p.messages.length === 0 && (
            <div className="empty" style={{ height: 'auto', paddingTop: 60 }}>
              <h3>What would you like to know?</h3>
              <div>Answers come only from the uploaded documents. If the answer is not there, the assistant says so.</div>
              <div className="hints">
                {EXAMPLES.map((q) => (
                  <div key={q} className="hint" onClick={() => send(q)}>{q}</div>
                ))}
              </div>
            </div>
          )}
          {p.messages.map((m) => (
            <div key={m.id} className={`msg ${m.role}`} onClick={() => m.role === 'assistant' && p.onSelectMessage(m.id)}>
              <div className="bubble" style={m.role === 'assistant' && p.selectedMessageId === m.id ? { borderColor: 'var(--accent)' } : undefined}>
                {m.role === 'user' ? (
                  <div style={{ whiteSpace: 'pre-wrap' }}>{m.content}</div>
                ) : m.error ? (
                  <div style={{ color: 'var(--bad)' }}>⚠ {m.error}</div>
                ) : m.streaming && !m.content ? (
                  <div className="stage"><span className="dot" /> {m.stage === 'generating' ? 'Generating…' : 'Retrieving passages…'}</div>
                ) : (
                  <AnswerText text={m.content} onCite={(n) => p.onSelectMessage(m.id, n)} />
                )}
              </div>
              <div className="meta">
                <span className="mono" title="Message id (also the request id in the server logs)">{m.id}</span>
                {m.role === 'assistant' && !m.streaming && m.trace?.timings_ms && (
                  <span>retrieval {ms(m.trace.timings_ms.retrieval)} · generation {ms(m.trace.timings_ms.generation)}</span>
                )}
                {m.role === 'assistant' && !m.streaming && m.sources && (
                  <span>{m.sources.filter((s) => s.cited).length}/{m.sources.length} sources cited</span>
                )}
                {m.role === 'assistant' && m.trace?.refused_by && <span className="badge warn">not found{m.trace.refused_by === 'relevance_gate' ? ' (no relevant passage)' : ''}</span>}
                {m.role === 'assistant' && !!m.trace?.injection_in_question?.length && <span className="badge bad">injection attempt flagged</span>}
                {m.role === 'assistant' && !m.streaming && !m.error && (
                  <span className="row" style={{ gap: 0 }}>
                    <button className={`icon-btn ${m.feedback === 1 ? 'active' : ''}`} title="Good answer" onClick={(e) => { e.stopPropagation(); p.onFeedback(m.id, m.feedback === 1 ? null : 1) }}>👍</button>
                    <button className={`icon-btn ${m.feedback === -1 ? 'active' : ''}`} title="Wrong or unhelpful" onClick={(e) => { e.stopPropagation(); p.onFeedback(m.id, m.feedback === -1 ? null : -1) }}>👎</button>
                  </span>
                )}
                {m.created_at && <span>{when(m.created_at)}</span>}
              </div>
            </div>
          ))}
          <div ref={bottom} />
        </div>
      </div>
      <div className="composer">
        <div className="composer-inner">
          {(categories.length > 0 || tags.length > 0) && (
            <div className="filters">
              <span>Scope:</span>
              {categories.map((c) => (
                <button key={c} className={`chip ${f.category === c ? 'on' : ''}`} onClick={() => p.onSettings((s) => ({ ...s, retrieval: { ...s.retrieval, filters: { ...s.retrieval.filters, category: f.category === c ? undefined : c } } }))}>
                  {c}
                </button>
              ))}
              {tags.map((t) => {
                const on = f.tags?.includes(t)
                return (
                  <button key={t} className={`chip ${on ? 'on' : ''}`} onClick={() => p.onSettings((s) => ({ ...s, retrieval: { ...s.retrieval, filters: { ...s.retrieval.filters, tags: on ? (f.tags ?? []).filter((x) => x !== t) : [...(f.tags ?? []), t] } } }))}>
                    #{t}
                  </button>
                )
              })}
              {(f.category || f.tags?.length) ? <button className="btn ghost small" onClick={() => p.onSettings((s) => ({ ...s, retrieval: { ...s.retrieval, filters: {} } }))}>clear</button> : <span className="muted">all documents</span>}
            </div>
          )}
          <div className="box">
            <textarea
              placeholder="Ask a question about the documents…  (Enter to send, Shift+Enter for a new line)"
              value={draft}
              rows={2}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  send(draft)
                }
              }}
            />
            {p.busy ? (
              <button className="btn send" onClick={p.onStop}>Stop</button>
            ) : (
              <button className="btn primary send" onClick={() => send(draft)} disabled={!draft.trim()}>Send</button>
            )}
          </div>
          <div className="small muted" style={{ marginTop: 6 }}>
            {p.settings.retrieval.mode} retrieval · top {p.settings.retrieval.top_k} · {p.settings.llm.model || 'default model'} · temp {p.settings.llm.temperature}
            {p.settings.mask_pii_in_answer ? ' · PII masked in answers' : ''}
          </div>
        </div>
      </div>
    </div>
  )
}
