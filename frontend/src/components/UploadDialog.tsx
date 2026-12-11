import { useState } from 'react'
import type { DocumentMeta, Folder, Health } from '../types'
import { MetadataEditor } from './MetadataEditor'

export interface UploadFields {
  strategy: string
  chunk_size: number
  overlap: number
  mask_pii: boolean
  ocr: boolean
  metadata: DocumentMeta
  folder_id: string | null
}

interface Props {
  health: Health | null
  folders: Folder[]
  initialFolderId: string | null
  initialFiles: File[]
  onClose: () => void
  onUpload: (file: File, fields: UploadFields) => Promise<string>
}

// Explanations shown next to each strategy: the "why" the reviewer asks for lives in the UI, not only in the README.
const STRATEGIES: Record<string, { title: string; why: string }> = {
  recursive: { title: 'Recursive (default)', why: 'Splits on paragraphs, then sentences; merges small pieces up to the chunk size with a sentence of overlap. Best general choice: chunks end on sentence boundaries.' },
  fixed: { title: 'Fixed window', why: 'Sliding window of N characters with overlap. The baseline every other strategy is measured against; can cut mid-sentence.' },
  page: { title: 'Per page', why: 'One chunk per page (per section for files without pages). Good when answers cite "page 4"; long pages fall back to recursive.' },
  section: { title: 'Per section', why: 'One chunk per heading. Best for policies and manuals where a heading names the topic; long sections fall back to recursive.' },
}

export function UploadDialog({ health, folders, initialFolderId, initialFiles, onClose, onUpload }: Props) {
  const [files, setFiles] = useState<File[]>(initialFiles)
  const [folderId, setFolderId] = useState<string>(initialFolderId ?? '')
  const [strategy, setStrategy] = useState('recursive')
  const [chunkSize, setChunkSize] = useState(1000)
  const [overlap, setOverlap] = useState(150)
  const [maskPii, setMaskPii] = useState(true)
  const [ocr, setOcr] = useState(true)
  const [meta, setMeta] = useState<DocumentMeta>({})
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const [log, setLog] = useState<string[]>([])
  const accept = '.pdf,.docx,.txt,.md'

  async function submit() {
    setBusy(true)
    const metadata = { ...meta }
    if (files.length > 1) delete metadata.title
    const lines: string[] = []
    for (const file of files) {
      lines.push(`⏳ ${file.name}…`)
      setLog([...lines])
      try {
        const result = await onUpload(file, { strategy, chunk_size: chunkSize, overlap, mask_pii: maskPii, ocr, metadata, folder_id: folderId || null })
        lines[lines.length - 1] = `✓ ${file.name}: ${result}`
      } catch (e) {
        lines[lines.length - 1] = `✗ ${file.name}: ${(e as Error).message}`
      }
      setLog([...lines])
    }
    setBusy(false)
    setFiles([])
  }

  return (
    <div className="overlay" onClick={busy ? undefined : onClose}>
      <div className="dialog" onClick={(e) => e.stopPropagation()}>
        <h2>Add knowledge</h2>
        <div
          className={`dropzone ${over ? 'over' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true) }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); setFiles([...files, ...Array.from(e.dataTransfer.files)]) }}
          onClick={() => document.getElementById('file-input')?.click()}
        >
          <input id="file-input" type="file" multiple accept={accept} style={{ display: 'none' }} onChange={(e) => setFiles([...files, ...Array.from(e.target.files ?? [])])} />
          {files.length === 0 ? (
            <div>
              <div className="ico">⇪</div>
              <b>Click to upload or drag and drop</b>
              <div className="small">PDF, DOCX, TXT or MD · up to {health?.defaults.max_upload_mb ?? 25} MB each{health && !health.ocr_available ? ' · OCR not installed on the server' : ''}</div>
            </div>
          ) : (
            <div className="row wrap" style={{ justifyContent: 'center' }}>
              {files.map((f, i) => (
                <span key={i} className="badge accent">{f.name}<button className="icon-btn" style={{ padding: '0 2px' }} onClick={(e) => { e.stopPropagation(); setFiles(files.filter((_, j) => j !== i)) }}>✕</button></span>
              ))}
            </div>
          )}
        </div>

        <div className="grid2" style={{ marginTop: 12 }}>
          <label className="field">
            <span className="lbl">Folder</span>
            <select value={folderId} onChange={(e) => setFolderId(e.target.value)}>
              <option value="">Top level of the garden</option>
              {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
            <div className="why">The folder's metadata is inherited; chats can be pinned to a folder.</div>
          </label>
        </div>

        <div className="lbl">Chunking strategy <span className="muted" style={{ fontWeight: 400 }}>chosen once: chunks are embedded at upload</span></div>
        <div className="strategy">
          {(health?.strategies ?? Object.keys(STRATEGIES)).map((s) => (
            <label key={s} className={strategy === s ? 'on' : ''}>
              <input type="radio" name="strategy" value={s} checked={strategy === s} onChange={() => setStrategy(s)} style={{ marginRight: 6 }} />
              <span className="t">{STRATEGIES[s]?.title ?? s}</span>
              <div className="why">{STRATEGIES[s]?.why}</div>
            </label>
          ))}
        </div>
        <div className="grid2">
          <label className="field">
            <span className="lbl">Chunk size <span>{chunkSize} chars ≈ {Math.round(chunkSize / 4)} tokens</span></span>
            <input type="range" min={300} max={2500} step={50} value={chunkSize} onChange={(e) => setChunkSize(Number(e.target.value))} />
            <div className="why">Smaller chunks retrieve precisely but lose context; larger ones carry context but dilute the match. ~1000 characters lets 4–5 chunks fit the context budget.</div>
          </label>
          <label className="field">
            <span className="lbl">Overlap <span>{overlap} chars</span></span>
            <input type="range" min={0} max={Math.min(600, chunkSize - 50)} step={10} value={overlap} onChange={(e) => setOverlap(Number(e.target.value))} />
            <div className="why">Text repeated at chunk boundaries so a sentence split across two chunks is still whole in one of them.</div>
          </label>
        </div>
        <div className="grid2">
          <label className="toggle">
            <input type="checkbox" checked={maskPii} onChange={(e) => setMaskPii(e.target.checked)} />
            <span>Mask personal data before indexing<div className="why">Emails, phones, PAN, Aadhaar, card numbers and IPs become placeholders such as [EMAIL_3fa2c1] before embedding; the originals go to a vault and come back in answers. The model never sees them.</div></span>
          </label>
          <label className="toggle">
            <input type="checkbox" checked={ocr} onChange={(e) => setOcr(e.target.checked)} disabled={health ? !health.ocr_available : false} />
            <span>OCR scanned pages<div className="why">Pages with no text layer are rendered and read with OCR; their chunks are marked so you know the text came from recognition.</div></span>
          </label>
        </div>

        <div className="lbl">Document metadata <span className="muted" style={{ fontWeight: 400 }}>optional · scopes retrieval; title applies to a single file</span></div>
        <MetadataEditor value={meta} onChange={setMeta} showTitle={files.length <= 1} />

        {log.length > 0 && <pre className="card" style={{ marginTop: 12, fontSize: 12 }}>{log.join('\n')}</pre>}
        <div className="row" style={{ justifyContent: 'flex-end', marginTop: 14 }}>
          <button className="btn" onClick={onClose} disabled={busy}>{log.length ? 'Close' : 'Cancel'}</button>
          <button className="btn primary" onClick={submit} disabled={busy || files.length === 0}>{busy ? 'Ingesting…' : `Upload ${files.length || ''}`}</button>
        </div>
      </div>
    </div>
  )
}
