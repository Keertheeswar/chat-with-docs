import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Chunk, Doc, DocumentMeta } from '../types'
import { bytes, when } from '../format'

interface Props {
  doc: Doc
  onBack: () => void
  onSaved: (doc: Doc) => void
  onDelete: (id: string) => void
  onError: (message: string) => void
}

export function DocumentView({ doc, onBack, onSaved, onDelete, onError }: Props) {
  const [chunks, setChunks] = useState<Chunk[]>([])
  const [meta, setMeta] = useState<DocumentMeta>(doc.metadata)
  const [extraKey, setExtraKey] = useState('')
  const [extraValue, setExtraValue] = useState('')
  const [saving, setSaving] = useState(false)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    setMeta(doc.metadata)
    api.chunks(doc.id).then(setChunks).catch((e) => onError(e.message))
  }, [doc.id])

  async function save() {
    setSaving(true)
    try {
      onSaved(await api.updateMetadata(doc.id, meta))
    } catch (e) {
      onError((e as Error).message)
    }
    setSaving(false)
  }

  const custom = Object.entries(meta).filter(([k]) => !['title', 'category', 'date', 'tags'].includes(k))
  const shown = filter ? chunks.filter((c) => c.text.toLowerCase().includes(filter.toLowerCase()) || c.section.toLowerCase().includes(filter.toLowerCase())) : chunks

  return (
    <div className="scroll">
      <div className="page">
        <button className="btn ghost small" onClick={onBack}>← back to chat</button>
        <div className="card" style={{ marginTop: 10 }}>
          <div className="row" style={{ alignItems: 'flex-start' }}>
            <div style={{ flex: 1 }}>
              <h2 style={{ fontSize: 17 }}>{doc.title || doc.filename}</h2>
              <div className="small muted">{doc.filename} · {bytes(doc.size_bytes)} · uploaded {when(doc.created_at)} · <span className="mono">{doc.id}</span></div>
            </div>
            <a className="btn small" href={`/api/documents/${doc.id}/file`} target="_blank" rel="noreferrer">Open original</a>
            <button className="btn small danger" onClick={() => onDelete(doc.id)}>Delete</button>
          </div>
          <div className="row wrap" style={{ marginTop: 10 }}>
            <span className="badge accent">{doc.strategy} · {doc.chunk_size}/{doc.overlap} chars</span>
            <span className="badge">{doc.chunk_count} chunks</span>
            {doc.pages !== null && <span className="badge">{doc.pages} pages</span>}
            {doc.ocr_pages.length > 0 && <span className="badge warn">OCR on page {doc.ocr_pages.join(', ')}</span>}
            {doc.pii_masked ? (
              <span className="badge ok">PII masked: {Object.keys(doc.pii_counts).length ? Object.entries(doc.pii_counts).map(([k, v]) => `${v} ${k}`).join(', ') : 'none found'}</span>
            ) : (
              <span className="badge warn">PII not masked</span>
            )}
            {doc.flagged_chunks > 0 && <span className="badge bad">{doc.flagged_chunks} chunk{doc.flagged_chunks > 1 ? 's' : ''} contain instructions</span>}
            {doc.warnings.map((w, i) => <span key={i} className="badge warn">{w}</span>)}
          </div>
        </div>

        <div className="card">
          <h3>Metadata <span className="muted small" style={{ fontWeight: 400 }}>used to scope retrieval from the chat</span></h3>
          <div className="grid2">
            <label className="field"><span className="lbl">Title</span><input type="text" value={meta.title ?? ''} onChange={(e) => setMeta({ ...meta, title: e.target.value })} /></label>
            <label className="field"><span className="lbl">Category</span><input type="text" value={meta.category ?? ''} onChange={(e) => setMeta({ ...meta, category: e.target.value })} /></label>
            <label className="field"><span className="lbl">Tags (comma separated)</span><input type="text" value={(meta.tags ?? []).join(', ')} onChange={(e) => setMeta({ ...meta, tags: e.target.value.split(',').map((t) => t.trim()).filter(Boolean) })} /></label>
            <label className="field"><span className="lbl">Date</span><input type="text" value={meta.date ?? ''} onChange={(e) => setMeta({ ...meta, date: e.target.value })} /></label>
          </div>
          {custom.map(([k, v]) => (
            <div className="row" key={k} style={{ marginBottom: 6 }}>
              <span className="badge">{k}</span>
              <input type="text" value={String(v)} onChange={(e) => setMeta({ ...meta, [k]: e.target.value })} />
              <button className="icon-btn" onClick={() => { const m = { ...meta }; delete m[k]; setMeta(m) }}>✕</button>
            </div>
          ))}
          <div className="row" style={{ marginBottom: 10 }}>
            <input type="text" placeholder="custom key" value={extraKey} onChange={(e) => setExtraKey(e.target.value)} />
            <input type="text" placeholder="value" value={extraValue} onChange={(e) => setExtraValue(e.target.value)} />
            <button className="btn small" disabled={!extraKey.trim() || !extraValue.trim()} onClick={() => { setMeta({ ...meta, [extraKey.trim().toLowerCase()]: extraValue.trim() }); setExtraKey(''); setExtraValue('') }}>Add</button>
          </div>
          <button className="btn primary" onClick={save} disabled={saving}>{saving ? 'Saving…' : 'Save metadata'}</button>
        </div>

        <div className="card">
          <div className="row" style={{ marginBottom: 10 }}>
            <h3 style={{ margin: 0, flex: 1 }}>Chunks ({shown.length}{filter ? ` of ${chunks.length}` : ''})</h3>
            <input type="text" placeholder="filter chunks…" value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: 220 }} />
          </div>
          <div className="small muted" style={{ marginBottom: 10 }}>
            Exactly what was embedded and indexed, in document order. Each chunk is embedded with its title and section prepended, so a short table row still carries its subject.
          </div>
          {shown.map((c) => (
            <div key={c.id} className={`chunk ${c.flagged ? 'flagged' : ''}`} style={c.flagged ? { borderColor: 'var(--bad)' } : undefined}>
              <div className="head">
                <span className="badge accent">#{c.ordinal + 1}</span>
                {c.page !== null && <span className="badge">page {c.page}</span>}
                {c.section && <span className="badge">{c.section}</span>}
                {c.kind === 'table' && <span className="badge ok">table</span>}
                {c.ocr && <span className="badge warn">OCR</span>}
                {c.flagged && <span className="badge bad">contains instructions</span>}
                <span className="mono" style={{ marginLeft: 'auto' }}>{c.id} · ~{c.token_estimate} tokens</span>
              </div>
              {c.kind === 'table' ? <ChunkTable text={c.text} /> : <pre style={{ fontFamily: 'var(--font)', fontSize: 13 }}>{c.text}</pre>}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function ChunkTable({ text }: { text: string }) {
  const rows = text.split('\n').filter((l) => !/^\s*\|[\s:|-]+\|\s*$/.test(l)).map((l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
  return (
    <table className="chunk-table">
      <thead><tr>{rows[0]?.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
      <tbody>{rows.slice(1).map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
    </table>
  )
}
