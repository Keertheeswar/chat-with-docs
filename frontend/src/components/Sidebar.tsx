import { useState } from 'react'
import type { Collection, Conversation, Doc, Health } from '../types'
import { bytes, short } from '../format'

interface Props {
  health: Health | null
  collections: Collection[]
  collectionId: string | null
  onSelectCollection: (id: string) => void
  onCreateCollection: (name: string) => void
  onDeleteCollection: (id: string) => void
  documents: Doc[]
  activeDocumentId: string | null
  onOpenDocument: (id: string) => void
  onUpload: () => void
  conversations: Conversation[]
  conversationId: string | null
  onSelectConversation: (id: string) => void
  onNewConversation: () => void
  onDeleteConversation: (id: string) => void
  evalActive: boolean
  onShowEval: () => void
}

export function Sidebar(p: Props) {
  const [newName, setNewName] = useState('')
  const [creating, setCreating] = useState(false)
  const collection = p.collections.find((c) => c.id === p.collectionId)

  return (
    <aside className="sidebar">
      <div className="section" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <img src="/favicon.svg" width={26} height={26} alt="" />
        <div>
          <div style={{ fontWeight: 600 }}>Chat with your documents</div>
          <div className="small muted">{p.health ? `${p.health.llm_model} · ${p.health.embedding_model}` : 'connecting…'}</div>
        </div>
      </div>

      <div className="section">
        <div className="section-title">
          <span>Collection</span>
          <button className="icon-btn" title="New collection" onClick={() => setCreating((v) => !v)}>＋</button>
        </div>
        {creating && (
          <form
            className="row"
            style={{ marginBottom: 8 }}
            onSubmit={(e) => {
              e.preventDefault()
              if (newName.trim()) p.onCreateCollection(newName.trim())
              setNewName('')
              setCreating(false)
            }}
          >
            <input type="text" autoFocus placeholder="Collection name" value={newName} onChange={(e) => setNewName(e.target.value)} />
            <button className="btn primary small">Create</button>
          </form>
        )}
        <div className="row">
          <select value={p.collectionId ?? ''} onChange={(e) => p.onSelectCollection(e.target.value)}>
            {p.collections.length === 0 && <option value="">No collections yet</option>}
            {p.collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.document_count})
              </option>
            ))}
          </select>
          {collection && (
            <button className="icon-btn" title="Delete this collection and everything in it" onClick={() => p.onDeleteCollection(collection.id)}>
              🗑
            </button>
          )}
        </div>
        {collection && <div className="small muted" style={{ marginTop: 6 }}>{collection.chunk_count} chunks · embedded with {collection.embedding_model}</div>}
      </div>

      <div className="section" style={{ flex: '0 1 auto', minHeight: 0, display: 'flex', flexDirection: 'column' }}>
        <div className="section-title">
          <span>Documents ({p.documents.length})</span>
          <button className="btn small primary" disabled={!p.collectionId} onClick={p.onUpload}>Upload</button>
        </div>
        <div className="scroll" style={{ maxHeight: '34vh' }}>
          {p.documents.length === 0 && <div className="small muted">Upload PDF, DOCX, TXT or Markdown files to start.</div>}
          {p.documents.map((d) => (
            <div key={d.id} className={`list-item ${p.activeDocumentId === d.id ? 'active' : ''}`} onClick={() => p.onOpenDocument(d.id)} title={d.filename}>
              <span>{icon(d.filename)}</span>
              <div className="grow">
                <div className="name">{d.title || d.filename}</div>
                <div className="sub">
                  {d.chunk_count} chunks · {d.strategy} · {bytes(d.size_bytes)}
                  {Object.keys(d.pii_counts).length > 0 && ' · PII masked'}
                  {d.flagged_chunks > 0 && ' · ⚠ flagged'}
                  {d.ocr_pages.length > 0 && ' · OCR'}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="section" style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', borderBottom: 0 }}>
        <div className="section-title">
          <span>Chats</span>
          <button className="btn small" disabled={!p.collectionId} onClick={p.onNewConversation}>New chat</button>
        </div>
        <div className="scroll">
          {p.conversations.map((c) => (
            <div key={c.id} className={`list-item ${!p.evalActive && p.conversationId === c.id ? 'active' : ''}`} onClick={() => p.onSelectConversation(c.id)}>
              <div className="grow">
                <div className="name">{short(c.title, 40)}</div>
                <div className="sub mono">{c.id} · {c.message_count ?? 0} msgs</div>
              </div>
              <button
                className="icon-btn actions"
                title="Delete chat"
                onClick={(e) => {
                  e.stopPropagation()
                  p.onDeleteConversation(c.id)
                }}
              >
                ✕
              </button>
            </div>
          ))}
        </div>
        <button className={`btn ${p.evalActive ? 'primary' : ''}`} style={{ marginTop: 10 }} disabled={!p.collectionId} onClick={p.onShowEval}>
          Evaluation
        </button>
      </div>
    </aside>
  )
}

function icon(filename: string) {
  const ext = filename.split('.').pop()?.toLowerCase()
  return ext === 'pdf' ? '📕' : ext === 'docx' ? '📘' : ext === 'md' ? '📝' : '📄'
}
