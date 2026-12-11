import { useEffect, useRef, useState } from 'react'
import type { Conversation, Facets, Health, Message, ModelsInfo, Stage, UISettings } from '../types'
import { AnswerText } from './AnswerText'
import { Orb } from './Orb'
import { SettingsPanel } from './SettingsPanel'
import { ms, when } from '../format'

interface Props {
  conversation: Conversation | null
  messages: Message[]
  busy: boolean
  settings: UISettings
  facets: Facets | null
  health: Health | null
  models: ModelsInfo | null
  selectedMessageId: string | null
  scopeLabel: string
  onAsk: (question: string) => void
  onStop: () => void
  onSelectMessage: (id: string, citeN?: number) => void
  onCite: (message: Message, n: number) => void
  onFeedback: (id: string, feedback: number | null) => void
  onSettings: (update: (s: UISettings) => UISettings) => void
  onNewChat: () => void
  onRename: (title: string) => void
  onKnowledge: () => void
  sourcesOpen: boolean
  onToggleSources: () => void
}

const EXAMPLES = [
  'How many days of leave accrue per month, and what is the cap?',
  'What is the hotel limit per night for a trip to Chennai?',
  'Which product has the longest warranty?',
  'What is the policy on bringing pets to the office?',
]

// Every stage the server can report, in order, with the label shown while it runs and once it is done.
const STAGES: { name: string; running: string; done: string }[] = [
  { name: 'guarding', running: 'Checking the question', done: 'Question checked' },
  { name: 'embedding', running: 'Embedding the question', done: 'Question embedded' },
  { name: 'vector_search', running: 'Searching by meaning (vectors)', done: 'Vector search' },
  { name: 'keyword_search', running: 'Searching by keywords (BM25)', done: 'Keyword search' },
  { name: 'fusing', running: 'Re-ranking with reciprocal rank fusion', done: 'Re-ranked' },
  { name: 'follow_up', running: 'Resolving what the question describes', done: 'Follow-up search' },  // only for a question that names something by description
  { name: 'packing', running: 'Packing passages into the context', done: 'Context packed' },
  { name: 'generating', running: 'Generating the answer', done: 'Answer generated' },
]

export function ChatPanel(p: Props) {
  const [draft, setDraft] = useState('')
  const [tuning, setTuning] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const [title, setTitle] = useState('')
  const bottom = useRef<HTMLDivElement>(null)
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth' }) }, [p.messages])

  const f = p.settings.retrieval.filters
  const setFilters = (filters: UISettings['retrieval']['filters']) => p.onSettings((s) => ({ ...s, retrieval: { ...s.retrieval, filters } }))
  function send(question: string) {
    if (!question.trim() || p.busy || !p.conversation) return
    setDraft('')
    p.onAsk(question.trim())
  }
  const modelName = p.settings.llm.model || p.health?.llm_model || 'model'

  return (
    <section className="agent" style={{ position: 'relative' }}>
      <div className="agent-head">
        <Orb size="small" thinking={p.busy} />
        <div className="grow" style={{ minWidth: 0 }}>
          {renaming && p.conversation ? (
            <form onSubmit={(e) => { e.preventDefault(); if (title.trim()) p.onRename(title.trim()); setRenaming(false) }}>
              <input type="text" autoFocus value={title} onChange={(e) => setTitle(e.target.value)} onBlur={() => setRenaming(false)} style={{ padding: '4px 8px' }} />
            </form>
          ) : (
            <div className="t ellipsis" title="Click to rename" style={{ cursor: p.conversation ? 'text' : 'default' }} onClick={() => { if (p.conversation) { setTitle(p.conversation.title); setRenaming(true) } }}>
              {p.conversation ? p.conversation.title : 'RAG Agent'}
            </div>
          )}
          <div className="s"><span className="led" /> RAG active · {modelName} · {p.scopeLabel}{p.conversation ? <span className="mono"> · {p.conversation.id}</span> : null}</div>
        </div>
        <button className="icon-btn" title="Change the knowledge this chat may read" onClick={p.onKnowledge} disabled={!p.conversation}>📚</button>
        <button className={`icon-btn ${p.sourcesOpen ? 'active' : ''}`} title="Show sources and the retrieval trace" onClick={p.onToggleSources}>🔍</button>
        <button className={`icon-btn ${tuning ? 'active' : ''}`} title="Retrieval and sampling for this chat" onClick={() => setTuning((v) => !v)}>⚙</button>
        <button className="icon-btn" title="New chat" onClick={p.onNewChat} style={{ fontSize: 18 }}>＋</button>
      </div>
      {tuning && (
        <div className="popover">
          <div className="row" style={{ marginBottom: 4 }}>
            <b className="grow">Query settings</b>
            <button className="btn small ghost" onClick={() => p.onSettings((s) => ({ ...s, llm: { ...s.llm, temperature: 0, top_p: 0.9, top_k: null, max_tokens: 400 }, retrieval: { ...s.retrieval, mode: 'hybrid', top_k: 5 } }))}>Reset to recommended</button>
            <button className="icon-btn" onClick={() => setTuning(false)}>✕</button>
          </div>
          <SettingsPanel settings={p.settings} onChange={p.onSettings} models={p.models} health={p.health} compact />
        </div>
      )}

      <div className="messages">
        {!p.conversation && (
          <div className="empty">
            <Orb size="big" />
            <h3>Start an agent chat</h3>
            <div>You first pick the folders or files the agent may read; every answer then cites the passages it came from.</div>
            <button className="btn primary" onClick={p.onNewChat}>New agent chat</button>
          </div>
        )}
        {p.conversation && p.messages.length === 0 && (
          <div className="empty" style={{ height: 'auto', paddingTop: 30 }}>
            <Orb size="big" />
            <h3>What would you like to know?</h3>
            <div>Answers come only from the selected knowledge. If the answer is not there, the agent says so.</div>
            <div className="hints">{EXAMPLES.map((q) => <div key={q} className="hint" onClick={() => send(q)}>{q}</div>)}</div>
          </div>
        )}
        {p.messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`} onClick={() => m.role === 'assistant' && p.onSelectMessage(m.id)}>
            {m.role === 'assistant' ? <Orb size="small" thinking={!!m.streaming} /> : <div className="avatar">You</div>}
            <div className="col">
              <div className={`bubble ${m.role === 'assistant' && p.selectedMessageId === m.id ? 'selected' : ''} ${m.role === 'assistant' && !m.streaming && m.content ? 'tada' : ''}`}>
                {m.role === 'user' ? m.content : (m.error || m.trace?.error) ? (
                  <div style={{ color: 'var(--bad)' }}>⚠ {m.error ?? m.content}</div>
                ) : (
                  <>
                    {m.streaming && <Pipeline stages={m.stages ?? []} generating={!!m.content} />}
                    {m.content && <div className={m.streaming ? 'caret' : ''}><AnswerText text={m.content} onCite={(n) => p.onCite(m, n)} /></div>}
                  </>
                )}
              </div>
              <div className="meta">
                <span className="mono" title="Message id (also the request id in the server logs)">{m.id}</span>
                {m.role === 'assistant' && !m.streaming && m.trace?.timings_ms && <span>retrieval {ms(m.trace.timings_ms.retrieval)} · generation {ms(m.trace.timings_ms.generation)}</span>}
                {m.role === 'assistant' && !m.streaming && m.sources && <span>{m.sources.filter((s) => s.cited).length}/{m.sources.length} cited</span>}
                {m.role === 'assistant' && m.trace?.refused_by && <span className="badge warn">not found{m.trace.refused_by === 'relevance_gate' ? ' (no relevant passage)' : ''}</span>}
                {m.role === 'assistant' && !!m.trace?.injection_in_question?.length && <span className="badge bad">injection attempt flagged</span>}
                {m.role === 'assistant' && !m.streaming && !m.error && (
                  <span className="fb">
                    <button className={`icon-btn ${m.feedback === 1 ? 'active' : ''}`} title="Good answer" onClick={(e) => { e.stopPropagation(); p.onFeedback(m.id, m.feedback === 1 ? null : 1) }}>👍</button>
                    <button className={`icon-btn ${m.feedback === -1 ? 'active' : ''}`} title="Wrong or unhelpful" onClick={(e) => { e.stopPropagation(); p.onFeedback(m.id, m.feedback === -1 ? null : -1) }}>👎</button>
                  </span>
                )}
                {m.created_at && <span>{when(m.created_at)}</span>}
              </div>
            </div>
          </div>
        ))}
        <div ref={bottom} />
      </div>

      <div className="composer">
        {p.facets && (p.facets.categories.length > 0 || p.facets.tags.length > 0) && (
          <div className="scope-bar">
            <span>Filter:</span>
            {p.facets.categories.map((c) => (
              <button key={c.value} className={`chip ${f.category === c.value ? 'on' : ''}`} title={`${c.chunks} chunks`} onClick={() => setFilters({ ...f, category: f.category === c.value ? undefined : c.value })}>{c.value}<span className="n">{c.chunks}</span></button>
            ))}
            {p.facets.tags.map((t) => {
              const on = f.tags?.includes(t.value)
              return <button key={t.value} className={`chip ${on ? 'on' : ''}`} title={`${t.chunks} chunks`} onClick={() => setFilters({ ...f, tags: on ? (f.tags ?? []).filter((x) => x !== t.value) : [...(f.tags ?? []), t.value] })}>#{t.value}<span className="n">{t.chunks}</span></button>
            })}
            {(f.category || f.tags?.length) ? <button className="btn ghost small" onClick={() => setFilters({})}>clear</button> : null}
          </div>
        )}
        <div className="box">
          <textarea
            placeholder={p.conversation ? 'Ask a question about your documents…' : 'Start a chat first'}
            value={draft}
            rows={2}
            disabled={!p.conversation}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(draft) } }}
          />
          {p.busy ? (
            <button className="btn send" title="Stop" onClick={p.onStop}>■</button>
          ) : (
            <button className="btn primary send" title="Send (Enter)" onClick={() => send(draft)} disabled={!draft.trim() || !p.conversation}>➤</button>
          )}
        </div>
        <div className="foot-note">
          <span>{p.settings.retrieval.mode} retrieval · top {p.settings.retrieval.top_k}</span>
          <span>temp {p.settings.llm.temperature} · top-p {p.settings.llm.top_p}</span>
          <span>{p.settings.reveal_pii ? 'personal data revealed from the vault' : 'personal data masked'}</span>
          {p.health && !p.health.ollama_reachable && <span style={{ color: 'var(--bad)' }}>Ollama offline</span>}
        </div>
      </div>
    </section>
  )
}

/** The live pipeline: a tick for each finished stage with its time, a spinner on the one running, "tadaa" at the end. */
function Pipeline({ stages, generating }: { stages: Stage[]; generating: boolean }) {
  const done = new Map(stages.filter((s) => s.done).map((s) => [s.name, s]))
  const lastReported = stages[stages.length - 1]
  const skipped = (name: string) => (name === 'follow_up' && !done.has(name)) || ((name === 'embedding' || name === 'vector_search') && done.has('keyword_search') && !done.has(name))
  const current = STAGES.find((s) => !done.has(s.name) && !skipped(s.name))?.name ?? null
  return (
    <div className="pipeline">
      {STAGES.filter((s) => !skipped(s.name) && !(s.name === 'keyword_search' && done.has('packing') && !done.has('keyword_search'))).map((s) => {
        const d = done.get(s.name)
        const running = s.name === current && (s.name !== 'generating' || !generating)
        if (!d && !running) return null
        return (
          <div key={s.name} className={`step ${d ? 'done' : ''}`}>
            {d ? <span className="tick">✓</span> : <span className="spinner" />}
            <span>{d ? s.done : s.running}{d?.detail ? <span className="d"> · {d.detail}</span> : null}</span>
            {d?.ms !== undefined && <span className="ms">{ms(d.ms)}</span>}
          </div>
        )
      })}
      {generating && lastReported?.name === 'generating' && <div className="step"><span className="spinner" /><span>Streaming the answer{lastReported.detail ? <span className="d"> · {lastReported.detail}</span> : null}</span></div>}
    </div>
  )
}
