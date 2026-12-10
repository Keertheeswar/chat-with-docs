import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Chunk, Doc, DocumentMeta, Folder } from '../types'
import { bytes, when } from '../format'
import { MetaChips, MetadataEditor } from './MetadataEditor'
import { inheritedMeta } from './KnowledgeHub'
import type { ViewerTarget } from './DocViewer'

interface Props {
  doc: Doc
  folders: Folder[]
  onBack: () => void
  onSaved: (doc: Doc) => void
  onDelete: (id: string) => void
  onView: (target: ViewerTarget) => void
  onMove: (doc: Doc, folderId: string | null) => void
  onError: (message: string) => void
  onFacetsChanged: () => void
}

export function DocumentView({ doc, folders, onBack, onSaved, onDelete, onView, onMove, onError, onFacetsChanged }: Props) {
  const [chunks, setChunks] = useState<Chunk[]>([])
  const [meta, setMeta] = useState<DocumentMeta>(doc.metadata)
  const [saving, setSaving] = useState(false)
  const [filter, setFilter] = useState('')
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState<DocumentMeta>({})
  const inherited = inheritedMeta(folders, doc.folder_id)

  useEffect(() => {
    setMeta(doc.metadata)
    api.chunks(doc.id).then(setChunks).catch((e) => onError(e.message))
  }, [doc.id])

  async function save() {
    setSaving(true)
    try {
      onSaved(await api.updateMetadata(doc.id, meta))
      onFacetsChanged()
    } catch (e) {
      onError((e as Error).message)
    }
    setSaving(false)
  }
  async function saveChunk(id: string) {
    try {
      const updated = await api.updateChunkMetadata(id, draft)
      setChunks(chunks.map((c) => (c.id === id ? updated : c)))
      setEditing(null)
      onFacetsChanged()
    } catch (e) {
      onError((e as Error).message)
    }
  }

  const shown = filter ? chunks.filter((c) => c.text.toLowerCase().includes(filter.toLowerCase()) || c.section.toLowerCase().includes(filter.toLowerCase())) : chunks
  return (
    <>
      <div className="ws-head">
        <button className="btn ghost small" onClick={onBack}>← Knowledge Hub</button>
        <div className="grow" />
        <label className="row small muted">Folder
          <select value={doc.folder_id ?? ''} onChange={(e) => onMove(doc, e.target.value || null)} style={{ width: 160, padding: '4px 8px' }}>
            <option value="">Top level</option>
            {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </label>
        <button className="btn small" onClick={() => onView({ doc, original: true })}>Open original</button>
        <button className="btn small danger" onClick={() => onDelete(doc.id)}>Delete</button>
      </div>
      <div className="ws-body">
        <div className="card">
          <h2 style={{ fontSize: 17 }}>{doc.title || doc.filename}</h2>
          <div className="small muted">{doc.filename} · {bytes(doc.size_bytes)} · uploaded {when(doc.created_at)} · <span className="mono">{doc.id}</span></div>
          <div className="row wrap" style={{ marginTop: 10 }}>
            <span className="badge accent">{doc.strategy} · {doc.chunk_size}/{doc.overlap} chars</span>
            <span className="badge">{doc.chunk_count} chunks</span>
            {doc.pages !== null && <span className="badge">{doc.pages} pages</span>}
            {doc.ocr_pages.length > 0 && <span className="badge warn">OCR on page {doc.ocr_pages.join(', ')}</span>}
            {doc.pii_masked ? <span className="badge ok">PII masked: {Object.keys(doc.pii_counts).length ? Object.entries(doc.pii_counts).map(([k, v]) => `${v} ${k}`).join(', ') : 'none found'}</span> : <span className="badge warn">PII not masked</span>}
            {doc.flagged_chunks > 0 && <span className="badge bad">{doc.flagged_chunks} chunk{doc.flagged_chunks > 1 ? 's' : ''} contain instructions</span>}
            {doc.warnings.map((w, i) => <span key={i} className="badge warn">{w}</span>)}
          </div>
        </div>

        <div className="card">
          <h3>Document metadata <span className="muted small" style={{ fontWeight: 400 }}>applies to every chunk; chunks can add or override below</span></h3>
          {Object.keys(inherited).length > 0 && <div className="row small muted" style={{ marginBottom: 8 }}>Inherited from folders: <MetaChips meta={{}} inherited={inherited} /></div>}
          <MetadataEditor value={meta} onChange={setMeta} showTitle />
          <button className="btn primary" style={{ marginTop: 10 }} onClick={save} disabled={saving}>{saving ? 'Saving…' : 'Save metadata'}</button>
        </div>

        <div className="card">
          <div className="row" style={{ marginBottom: 8 }}>
            <h3 style={{ margin: 0, flex: 1 }}>Chunks ({shown.length}{filter ? ` of ${chunks.length}` : ''})</h3>
            <input type="text" placeholder="filter chunks…" value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: 220 }} />
          </div>
          <div className="small muted" style={{ marginBottom: 10 }}>
            Exactly what was embedded and indexed, in document order. Each chunk is embedded with its title and section prepended. Click "Tag" to give one chunk its own metadata, for example to mark a single table as <i>category: pricing</i>.
          </div>
          {shown.map((c) => (
            <div key={c.id} className={`chunk ${c.flagged ? 'flagged' : ''}`}>
              <div className="head">
                <span className="badge accent">#{c.ordinal + 1}</span>
                {c.page !== null && <span className="badge">page {c.page}</span>}
                {c.section && <span className="badge">{c.section}</span>}
                {c.kind === 'table' && <span className="badge ok">table</span>}
                {c.ocr && <span className="badge warn">OCR</span>}
                {c.flagged && <span className="badge bad">contains instructions</span>}
                <MetaChips meta={c.metadata} />
                <span className="mono" style={{ marginLeft: 'auto' }}>{c.id} · ~{c.token_estimate} tokens</span>
                <button className="btn small ghost" onClick={() => { setEditing(editing === c.id ? null : c.id); setDraft(c.metadata) }}>{editing === c.id ? 'Close' : 'Tag'}</button>
              </div>
              {c.kind === 'table' ? <ChunkTable text={c.text} /> : <div className="body">{c.text}</div>}
              {editing === c.id && (
                <div className="meta-edit">
                  <div className="small muted" style={{ marginBottom: 6 }}>Chunk metadata: adds to the document's; same key overrides it; tags are merged.</div>
                  <MetadataEditor value={draft} onChange={setDraft} compact />
                  <div className="row" style={{ marginTop: 8 }}>
                    <button className="btn primary small" onClick={() => saveChunk(c.id)}>Save chunk metadata</button>
                    <button className="btn small ghost" onClick={() => { setDraft({}); }}>Clear</button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </>
  )
}

export function ChunkTable({ text }: { text: string }) {
  const rows = text.split('\n').filter((l) => !/^\s*\|[\s:|-]+\|\s*$/.test(l)).map((l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
  return (
    <table className="chunk-table">
      <thead><tr>{rows[0]?.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
      <tbody>{rows.slice(1).map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
    </table>
  )
}
