import { useState } from 'react'
import type { Collection, Conversation, Health } from '../types'
import { Orb } from './Orb'
import { short } from '../format'

export type NavPage = 'knowledge' | 'agents' | 'eval'

interface Props {
  page: NavPage
  onPage: (page: NavPage) => void
  health: Health | null
  collections: Collection[]
  collectionId: string | null
  onSelectCollection: (id: string) => void
  onCreateCollection: (name: string) => void
  onDeleteCollection: (id: string) => void
  conversations: Conversation[]
  conversationId: string | null
  onSelectConversation: (id: string) => void
  onNewConversation: () => void
  onDeleteConversation: (id: string) => void
  theme: 'dark' | 'light'
  onTheme: (theme: 'dark' | 'light') => void
  onOpenSettings: () => void
  documentCount: number
}

export function Nav(p: Props) {
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const garden = p.collections.find((c) => c.id === p.collectionId)
  return (
    <aside className="nav">
      <div className="brand">
        <Orb />
        <div>
          <div className="t">DocChat</div>
          <div className="s">RAG over your documents</div>
        </div>
      </div>

      <div className="nav-section">
        <div className="nav-title">
          <span>Knowledge garden</span>
          <button className="icon-btn" title="New garden (a separate index)" onClick={() => setCreating((v) => !v)}>＋</button>
        </div>
        {creating && (
          <form className="row" style={{ marginBottom: 8 }} onSubmit={(e) => { e.preventDefault(); if (name.trim()) p.onCreateCollection(name.trim()); setName(''); setCreating(false) }}>
            <input type="text" autoFocus placeholder="Garden name" value={name} onChange={(e) => setName(e.target.value)} />
            <button className="btn primary small">Create</button>
          </form>
        )}
        <div className="row">
          <select value={p.collectionId ?? ''} onChange={(e) => p.onSelectCollection(e.target.value)}>
            {p.collections.length === 0 && <option value="">No garden yet</option>}
            {p.collections.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.document_count} docs</option>)}
          </select>
          {garden && <button className="icon-btn" title="Delete this garden and everything in it" onClick={() => p.onDeleteCollection(garden.id)}>🗑</button>}
        </div>
      </div>

      <div className="nav-section">
        <div className="nav-title"><span>Workspace</span></div>
        <div className={`nav-item ${p.page === 'knowledge' ? 'active' : ''}`} onClick={() => p.onPage('knowledge')}>
          <span className="ico">📚</span> Knowledge Hub <span className="cnt">{p.documentCount}</span>
        </div>
        <div className={`nav-item ${p.page === 'agents' ? 'active' : ''}`} onClick={() => p.onPage('agents')}>
          <span className="ico">✦</span> RAG Agents <span className="cnt">{p.conversations.length}</span>
        </div>
        <div className={`nav-item ${p.page === 'eval' ? 'active' : ''}`} onClick={() => p.onPage('eval')}>
          <span className="ico">◎</span> Evaluation
        </div>
      </div>

      <div className="nav-section" style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
        <div className="nav-title">
          <span>Chats</span>
          <button className="icon-btn" title="New chat" disabled={!p.collectionId} onClick={p.onNewConversation}>＋</button>
        </div>
        <div className="scroll">
          {p.conversations.length === 0 && <div className="small muted" style={{ padding: '4px 10px' }}>No chats yet.</div>}
          {p.conversations.map((c) => (
            <div key={c.id} className={`chat-item ${p.conversationId === c.id ? 'active' : ''}`} onClick={() => p.onSelectConversation(c.id)} title={c.id}>
              <div className="grow">
                <div className="name ellipsis">{short(c.title, 34)}</div>
                <div className="sub ellipsis">{c.message_count ?? 0} msgs · {(c.folder_ids?.length || c.document_ids?.length) ? 'scoped' : 'all knowledge'} · <span className="mono">{c.id.slice(5, 13)}</span></div>
              </div>
              <button className="icon-btn x" title="Delete chat" onClick={(e) => { e.stopPropagation(); p.onDeleteConversation(c.id) }}>✕</button>
            </div>
          ))}
        </div>
      </div>

      <div className="nav-foot">
        <div className="status">
          <span className={`led ${p.health?.ollama_reachable ? '' : 'off'}`} />
          {p.health ? `${p.health.llm_model} · ${p.health.ollama_reachable ? 'online' : 'Ollama offline'}` : 'connecting…'}
        </div>
        <div className="row">
          <button className="btn small grow" onClick={p.onOpenSettings}>⚙ Model &amp; retrieval</button>
          <button className="btn small" title="Switch theme" onClick={() => p.onTheme(p.theme === 'dark' ? 'light' : 'dark')}>{p.theme === 'dark' ? '☀' : '☾'}</button>
        </div>
      </div>
    </aside>
  )
}
