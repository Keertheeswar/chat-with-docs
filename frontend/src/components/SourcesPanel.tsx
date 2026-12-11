import { useEffect, useState } from 'react'
import type { Doc, Message } from '../types'
import { ms } from '../format'
import type { ViewerTarget } from './DocViewer'
import { sentenceFor } from '../highlight'

interface Props {
  message: Message | null
  flashN: number | null
  documents: Doc[]
  onView: (target: ViewerTarget) => void
}

export function SourcesPanel({ message, flashN, documents, onView }: Props) {
  const [open, setOpen] = useState<Record<string, boolean>>({})
  useEffect(() => {
    if (flashN !== null) document.getElementById(`source-${flashN}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [flashN, message?.id])

  if (!message) return <div className="empty"><div>Ask a question, then click an answer to see which passages were retrieved and why.</div></div>
  const t = message.trace
  return (
    <div className="ws-body">
      <div className="lbl" style={{ marginBottom: 8 }}>Passages shown to the model ({message.sources.length}) <span className="mono">{message.id}</span></div>
      {message.sources.length === 0 && <div className="small muted">No passage passed the relevance gate.</div>}
      {message.sources.map((s) => {
        const doc = documents.find((d) => d.id === s.document_id)
        return (
          <div key={s.n} id={`source-${s.n}`} className={`source ${s.cited ? 'cited' : ''} ${flashN === s.n ? 'flash' : ''}`}>
            <div className="head">
              <span className="cite">{s.n}</span>
              <span className="ellipsis" style={{ fontWeight: 600, flex: 1 }} title={s.filename}>{s.filename}</span>
              {s.cited ? <span className="badge ok">cited</span> : <span className="badge">not cited</span>}
              {doc && <button className="btn small ghost" onClick={() => onView({ doc, chunkId: s.chunk_id, sentence: sentenceFor(message.content, s.n), page: s.page })}>View in document</button>}
            </div>
            <div className="small muted" style={{ marginBottom: 6 }}>
              {s.page ? `page ${s.page} · ` : ''}{s.section ? `${s.section} · ` : ''}{s.kind === 'table' ? 'table · ' : ''}score {s.score} · {s.why}
              {s.flagged && <span className="badge bad" style={{ marginLeft: 6 }}>contains instructions</span>}
            </div>
            <div className={`text ${open[s.chunk_id] ? 'open' : ''}`}>{s.text}</div>
            {s.text.length > 300 && <button className="btn ghost small" onClick={() => setOpen({ ...open, [s.chunk_id]: !open[s.chunk_id] })}>{open[s.chunk_id] ? 'less' : 'more'}</button>}
          </div>
        )
      })}
      {t && (
        <div className="card" style={{ marginTop: 10 }}>
          <h3>Trace</h3>
          <dl className="kv">
            <dt>request id</dt><dd>{message.id}</dd>
            {Object.entries(t.timings_ms ?? {}).map(([k, v]) => <Row key={k} k={k.replace('_', ' ')} v={ms(v)} />)}
            <dt>mode / top-k</dt><dd>{String(t.retrieval?.mode)} / {String(t.retrieval?.top_k)}</dd>
            <dt>scope</dt><dd>{t.retrieval?.scope_chunks == null ? 'whole garden' : `${String(t.retrieval.scope_chunks)} chunks`}</dd>
            <dt>candidates</dt><dd>{t.candidates ?? '-'}</dd>
            <dt>best similarity</dt><dd>{t.best_similarity ?? '-'}</dd>
            <dt>context chars</dt><dd>{t.context_chars ?? '-'}</dd>
            <dt>prompt chars</dt><dd>{t.prompt_chars ?? '-'}</dd>
            <dt>model</dt><dd>{String(t.llm?.model)} · temp {String(t.llm?.temperature)} · top_p {String(t.llm?.top_p)}</dd>
            <dt>refused by</dt><dd>{t.refused_by ?? 'no'}</dd>
            <dt>citations removed</dt><dd>{t.citations_removed ?? 0}</dd>
            <dt>follow-up search</dt><dd>{t.follow_up ? (t.follow_up.resolved ? `'${t.follow_up.resolved}', ${t.follow_up.passages_added} passages added` : 'not resolved') : 'not needed'}</dd>
            <dt>citation check</dt><dd>{t.citation_check ? `${t.citation_check.added} added, ${t.citation_check.corrected} moved` : '-'}</dd>
            <dt>injection in question</dt><dd>{t.injection_in_question?.length ? t.injection_in_question.join('; ') : 'none'}</dd>
            <dt>PII masked in answer</dt><dd>{t.pii_masked_in_answer && Object.keys(t.pii_masked_in_answer).length ? JSON.stringify(t.pii_masked_in_answer) : 'none'}</dd>
          </dl>
        </div>
      )}
    </div>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return <><dt>{k}</dt><dd>{v}</dd></>
}
