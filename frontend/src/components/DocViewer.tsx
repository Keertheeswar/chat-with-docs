import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Chunk, Doc } from '../types'
import { keyTerms, markText } from '../highlight'
import { fileKind } from './KnowledgeHub'

export interface ViewerTarget {
  doc: Doc
  chunkId?: string // passage to scroll to and highlight
  sentence?: string // the answer sentence whose words are marked in yellow
  page?: number | null
  original?: boolean // open the original file instead of the passage view
}

/** Overlay that shows a document in place: the passage view with highlighted words, or the original file. */
export function DocViewer({ target, onClose }: { target: ViewerTarget; onClose: () => void }) {
  const [mode, setMode] = useState<'passages' | 'original'>(target.original ? 'original' : 'passages')
  const [chunks, setChunks] = useState<Chunk[]>([])
  const [text, setText] = useState<string | null>(null)
  const [stored, setStored] = useState<boolean | null>(null)
  const [pageImages, setPageImages] = useState<boolean>(true) // server-rendered PNGs; falls back to the browser's PDF viewer
  const kind = fileKind(target.doc.filename)
  const fileUrl = `/api/documents/${target.doc.id}/file`
  const terms = keyTerms(target.sentence ?? '')

  useEffect(() => {
    setMode(target.original ? 'original' : 'passages')
    api.chunks(target.doc.id).then(setChunks).catch(() => setChunks([]))
    fetch(fileUrl, { method: 'HEAD' }).then((r) => setStored(r.ok)).catch(() => setStored(false))
    if (kind === 'pdf') fetch(`/api/documents/${target.doc.id}/pages/1.png`, { method: 'HEAD' }).then((r) => setPageImages(r.ok)).catch(() => setPageImages(false))
    if (kind === 'txt' || kind === 'md') fetch(fileUrl).then((r) => (r.ok ? r.text() : null)).then(setText).catch(() => setText(null))
  }, [target.doc.id, target.chunkId, target.original])

  useEffect(() => {
    if (mode === 'passages' && target.chunkId) setTimeout(() => document.getElementById(`view-${target.chunkId}`)?.scrollIntoView({ block: 'center' }), 50)
    if (mode === 'original' && target.page) setTimeout(() => document.getElementById(`page-${target.page}`)?.scrollIntoView({ block: 'start' }), 150)
  }, [mode, chunks, target.chunkId, target.page])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="overlay" onClick={onClose}>
      <div className="dialog" style={{ width: 'min(1000px, 96vw)', height: '90vh', display: 'flex', flexDirection: 'column' }} onClick={(e) => e.stopPropagation()}>
        <div className="row" style={{ marginBottom: 10 }}>
          <span className={`file-ico ${kind}`}>{kind.toUpperCase().slice(0, 4)}</span>
          <div className="grow">
            <div style={{ fontWeight: 600 }}>{target.doc.title || target.doc.filename}</div>
            <div className="small muted">{target.doc.filename}{target.page ? ` · page ${target.page}` : ''}{terms.length ? ` · ${terms.length} words from the answer highlighted` : ''}</div>
          </div>
          <div className="seg">
            <button className={mode === 'passages' ? 'on' : ''} onClick={() => setMode('passages')}>Passages</button>
            <button className={mode === 'original' ? 'on' : ''} onClick={() => setMode('original')}>Original</button>
          </div>
          <a className="btn small" href={fileUrl} download={target.doc.filename}>Download</a>
          <button className="icon-btn" onClick={onClose} title="Close (Esc)">✕</button>
        </div>
        {mode === 'passages' ? (
          <div className="scroll" style={{ paddingRight: 6 }}>
            {target.sentence && <div className="card flat" style={{ fontSize: 13 }}><span className="muted">Answer sentence: </span>{target.sentence}</div>}
            {chunks.map((c) => {
              const hit = c.id === target.chunkId
              return (
                <div key={c.id} id={`view-${c.id}`} className="chunk" style={hit ? { borderColor: 'var(--accent)', boxShadow: '0 0 0 3px var(--accent-soft)' } : { opacity: target.chunkId ? 0.8 : 1 }}>
                  <div className="head">
                    <span className={`badge ${hit ? 'accent' : ''}`}>#{c.ordinal + 1}</span>
                    {c.page !== null && <span className="badge">page {c.page}</span>}
                    {c.section && <span className="badge">{c.section}</span>}
                    {hit && <span className="badge ok">cited passage</span>}
                  </div>
                  <div className="body">{hit || !target.chunkId ? markText(c.text, terms) : c.text}</div>
                </div>
              )
            })}
          </div>
        ) : stored === false ? (
          <div className="empty"><div>The original file was not kept for this document (it was indexed from the command line before copies were stored). The passages tab holds the full extracted text.</div></div>
        ) : kind === 'pdf' && pageImages && target.doc.pages ? (
          <div className="scroll" style={{ background: 'var(--bg-2)', borderRadius: 10, padding: 10 }}>
            {Array.from({ length: target.doc.pages }, (_, i) => i + 1).map((n) => (
              <div key={n} id={`page-${n}`} style={{ marginBottom: 10, outline: n === target.page ? '2px solid var(--accent)' : 'none', borderRadius: 6 }}>
                <img src={`/api/documents/${target.doc.id}/pages/${n}.png`} alt={`page ${n}`} loading={n <= 2 ? 'eager' : 'lazy'} style={{ width: '100%', display: 'block', borderRadius: 6, background: '#fff' }} />
                <div className="small muted" style={{ textAlign: 'center', padding: 4 }}>page {n}{n === target.page ? ' · cited' : ''}</div>
              </div>
            ))}
          </div>
        ) : kind === 'pdf' ? (
          <iframe title="original" src={`${fileUrl}#page=${target.page ?? 1}`} style={{ flex: 1, border: 0, borderRadius: 10, background: '#fff' }} />
        ) : text !== null ? (
          <pre className="scroll card" style={{ fontFamily: 'var(--font)', fontSize: 13 }}>{markText(text, terms)}</pre>
        ) : (
          <div className="empty"><div>Word files cannot be rendered in the browser. <a href={fileUrl} download={target.doc.filename}>Download the original</a>, or read the passages tab, which holds the full extracted text.</div></div>
        )}
      </div>
    </div>
  )
}
