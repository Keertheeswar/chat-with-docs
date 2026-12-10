import { useState } from 'react'
import type { Doc, Folder } from '../types'
import { bytes, when } from '../format'
import { MetaChips } from './MetadataEditor'

interface Props {
  gardenName: string
  folders: Folder[]
  documents: Doc[]
  activeFolderId: string | null
  onSelectFolder: (id: string | null) => void
  onOpenDocument: (id: string) => void
  onUploadFiles: (files: File[]) => void
  onUploadClick: () => void
  onNewFolder: (parentId: string | null) => void
  onEditFolder: (folder: Folder) => void
  onDeleteFolder: (folder: Folder) => void
}

export function fileKind(filename: string) {
  return (filename.split('.').pop() ?? '').toLowerCase()
}

/** Folder metadata including what the parents contribute (the server does the same merge for retrieval). */
export function inheritedMeta(folders: Folder[], folderId: string | null) {
  const chain: Folder[] = []
  let id = folderId
  const seen = new Set<string>()
  while (id && !seen.has(id)) {
    seen.add(id)
    const f = folders.find((x) => x.id === id)
    if (!f) break
    chain.unshift(f)
    id = f.parent_id
  }
  const meta: Record<string, string | string[]> = {}
  const tags = new Set<string>()
  for (const f of chain) {
    for (const [k, v] of Object.entries(f.metadata)) if (k !== 'tags' && v !== undefined) meta[k] = v
    for (const t of f.metadata.tags ?? []) tags.add(t)
  }
  if (tags.size) meta.tags = Array.from(tags)
  return meta
}

export function KnowledgeHub(p: Props) {
  const [over, setOver] = useState(false)
  const folder = p.folders.find((f) => f.id === p.activeFolderId) ?? null
  const children = p.folders.filter((f) => (f.parent_id ?? null) === (p.activeFolderId ?? null))
  const docs = p.documents.filter((d) => (d.folder_id ?? null) === (p.activeFolderId ?? null))
  const crumbs: Folder[] = []
  for (let f = folder; f; f = p.folders.find((x) => x.id === f!.parent_id) ?? null) crumbs.unshift(f)

  return (
    <>
      <div className="ws-head">
        <div>
          <h2>Knowledge Hub</h2>
          <div className="crumbs">
            <span style={{ cursor: 'pointer' }} onClick={() => p.onSelectFolder(null)}>{p.gardenName}</span>
            {crumbs.map((c) => <span key={c.id} className="row" style={{ gap: 6 }}>› <b style={{ cursor: 'pointer' }} onClick={() => p.onSelectFolder(c.id)}>{c.name}</b></span>)}
          </div>
        </div>
        <div className="grow" />
        <button className="btn small" onClick={() => p.onNewFolder(p.activeFolderId)}>＋ Folder</button>
        <button className="btn small primary" onClick={p.onUploadClick}>＋ Add knowledge</button>
      </div>
      <div className="ws-body">
        <div
          className={`dropzone ${over ? 'over' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true) }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); p.onUploadFiles(Array.from(e.dataTransfer.files)) }}
          onClick={p.onUploadClick}
        >
          <div className="ico">⇪</div>
          <b>Click to upload or drag and drop</b>
          <div className="small">PDF, TXT, MD or DOCX · scanned PDFs go through OCR · personal data is masked before indexing</div>
          {folder && <div className="small" style={{ marginTop: 4 }}>into <b>{folder.name}</b></div>}
        </div>

        {folder && (
          <div className="card flat" style={{ marginTop: 14, marginBottom: 6 }}>
            <div className="row">
              <span>📁</span>
              <b>{folder.name}</b>
              <MetaChips meta={folder.metadata} inherited={inheritedMeta(p.folders, folder.parent_id)} />
              <div className="grow" />
              <button className="btn small ghost" onClick={() => p.onEditFolder(folder)}>Edit metadata</button>
              <button className="btn small ghost danger" onClick={() => p.onDeleteFolder(folder)}>Delete folder</button>
            </div>
          </div>
        )}

        {children.length > 0 && (
          <div className="tree">
            {children.map((f) => (
              <div key={f.id} className="tree-row" onClick={() => p.onSelectFolder(f.id)}>
                <span>📁</span>
                <span style={{ fontWeight: 500 }}>{f.name}</span>
                <span className="meta-pill">{f.document_count} docs</span>
                <MetaChips meta={f.metadata} />
                <span className="acts">
                  <button className="icon-btn" title="Edit folder" onClick={(e) => { e.stopPropagation(); p.onEditFolder(f) }}>✎</button>
                  <button className="icon-btn" title="Delete folder (contents move up)" onClick={(e) => { e.stopPropagation(); p.onDeleteFolder(f) }}>✕</button>
                </span>
              </div>
            ))}
          </div>
        )}

        <table className="table" style={{ marginTop: 10 }}>
          <thead><tr><th>File name</th><th>Status</th><th>Metadata</th><th className="num">Chunks</th><th>Added</th><th className="num">Size</th></tr></thead>
          <tbody>
            {docs.length === 0 && <tr><td colSpan={6} className="muted small">No documents here yet.</td></tr>}
            {docs.map((d) => (
              <tr key={d.id} className="click" onClick={() => p.onOpenDocument(d.id)}>
                <td>
                  <span className="row">
                    <span className={`file-ico ${fileKind(d.filename)}`}>{fileKind(d.filename).toUpperCase().slice(0, 4)}</span>
                    <span className="grow">
                      <div className="ellipsis" style={{ fontWeight: 500, maxWidth: 260 }}>{d.title || d.filename}</div>
                      <div className="small muted ellipsis" style={{ maxWidth: 260 }}>{d.filename} · {bytes(d.size_bytes)} · {d.strategy} · {when(d.created_at)}{d.ocr_pages.length ? ' · OCR' : ''}{Object.keys(d.pii_counts).length ? ' · PII masked' : ''}{d.flagged_chunks ? ' · ⚠ instructions' : ''}</div>
                    </span>
                  </span>
                </td>
                <td>{d.status === 'ready' ? <span className="badge ok">Indexed</span> : d.status === 'failed' ? <span className="badge bad" title={d.error}>Failed</span> : <span className="badge warn">Processing</span>}</td>
                <td><MetaChips meta={d.metadata} inherited={inheritedMeta(p.folders, d.folder_id)} /></td>
                <td className="num">{d.chunk_count}</td>
                <td className="small muted">{when(d.created_at)}</td>
                <td className="num small muted">{bytes(d.size_bytes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
