import { useEffect, useState } from 'react'
import type { Message } from '../types'
import { ms } from '../format'

export function SourcesPanel({ message, flashN }: { message: Message | null; flashN: number | null }) {
  const [open, setOpen] = useState<Record<string, boolean>>({})
  useEffect(() => {
    if (flashN !== null) document.getElementById(`source-${flashN}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [flashN, message?.id])

  if (!message) return <div className="empty"><div>Ask a question to see which passages were retrieved and why.</div></div>
  const t = message.trace
  return (
    <div className="scroll" style={{ padding: 14 }}>
      <div className="section-title"><span>Passages shown to the model ({message.sources.length})</span></div>
      {message.sources.length === 0 && <div className="small muted">No passage passed the relevance gate.</div>}
      {message.sources.map((s) => (
        <div key={s.n} id={`source-${s.n}`} className={`source ${s.cited ? 'cited' : ''} ${flashN === s.n ? 'flash' : ''}`}>
          <div className="head">
            <span className="cite">{s.n}</span>
            <span style={{ fontWeight: 600, flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.filename}>{s.filename}</span>
            {s.cited ? <span className="badge ok">cited</span> : <span className="badge">not cited</span>}
          </div>
          <div className="small muted" style={{ marginBottom: 6 }}>
            {s.page ? `page ${s.page} · ` : ''}{s.section ? `${s.section} · ` : ''}{s.kind === 'table' ? 'table · ' : ''}score {s.score} · {s.why}
            {s.flagged && <span className="badge bad" style={{ marginLeft: 6 }}>contains instructions</span>}
          </div>
          <div className={`text ${open[s.chunk_id] ? 'open' : ''}`}>{s.text}</div>
          {s.text.length > 300 && (
            <button className="btn ghost small" onClick={() => setOpen({ ...open, [s.chunk_id]: !open[s.chunk_id] })}>{open[s.chunk_id] ? 'less' : 'more'}</button>
          )}
        </div>
      ))}
      {t && (
        <>
          <div className="section-title" style={{ marginTop: 16 }}><span>Trace</span></div>
          <dl className="kv">
            <dt>request id</dt><dd>{message.id}</dd>
            <dt>retrieval</dt><dd>{ms(t.timings_ms?.retrieval)}</dd>
            <dt>generation</dt><dd>{ms(t.timings_ms?.generation)}</dd>
            <dt>mode / top-k</dt><dd>{String(t.retrieval?.mode)} / {String(t.retrieval?.top_k)}</dd>
            <dt>candidates</dt><dd>{t.candidates ?? '-'}</dd>
            <dt>best similarity</dt><dd>{t.best_similarity ?? '-'}</dd>
            <dt>context chars</dt><dd>{t.context_chars ?? '-'}</dd>
            <dt>prompt chars</dt><dd>{t.prompt_chars ?? '-'}</dd>
            <dt>model</dt><dd>{String(t.llm?.model)} · temp {String(t.llm?.temperature)} · top_p {String(t.llm?.top_p)}</dd>
            <dt>refused by</dt><dd>{t.refused_by ?? 'no'}</dd>
            <dt>citations removed</dt><dd>{t.citations_removed ?? 0}</dd>
            <dt>injection in question</dt><dd>{t.injection_in_question?.length ? t.injection_in_question.join('; ') : 'none'}</dd>
            <dt>PII masked in answer</dt><dd>{t.pii_masked_in_answer && Object.keys(t.pii_masked_in_answer).length ? JSON.stringify(t.pii_masked_in_answer) : 'none'}</dd>
          </dl>
        </>
      )}
    </div>
  )
}
