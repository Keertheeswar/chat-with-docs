import { useState } from 'react'
import type { Collection, Health } from '../types'
import { Orb } from './Orb'

export type Page = 'home' | 'knowledge' | 'agents' | 'eval'

interface Props {
  page: Page
  onPage: (page: Page) => void
  health: Health | null
  collections: Collection[]
  collectionId: string | null
  onSelectCollection: (id: string) => void
  onCreateCollection: (name: string) => void
  onDeleteCollection: (id: string) => void
  theme: 'dark' | 'light'
  onTheme: (theme: 'dark' | 'light') => void
  onOpenSettings: () => void
}

/** One slim bar across the top; the rest of the screen belongs to whichever area the user chose on the home screen. */
export function TopBar(p: Props) {
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const garden = p.collections.find((c) => c.id === p.collectionId)
  return (
    <header className="topbar">
      <div className="brand" style={{ padding: 0, cursor: 'pointer' }} onClick={() => p.onPage('home')}>
        <Orb size="small" />
        <div><div className="t">DocChat</div></div>
      </div>
      <nav className="toplinks">
        {([['home', 'Home'], ['knowledge', 'Knowledge Hub'], ['agents', 'RAG Agents'], ['eval', 'Evaluation']] as [Page, string][]).map(([id, label]) => (
          <button key={id} className={p.page === id ? 'on' : ''} onClick={() => p.onPage(id)}>{label}</button>
        ))}
      </nav>
      <div className="grow" />
      <div className="row" style={{ gap: 6 }}>
        <span className="small muted">Garden</span>
        <select value={p.collectionId ?? ''} onChange={(e) => p.onSelectCollection(e.target.value)} style={{ width: 200, padding: '5px 8px' }}>
          {p.collections.length === 0 && <option value="">No garden yet</option>}
          {p.collections.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.document_count} docs</option>)}
        </select>
        {creating ? (
          <form className="row" onSubmit={(e) => { e.preventDefault(); if (name.trim()) p.onCreateCollection(name.trim()); setName(''); setCreating(false) }}>
            <input type="text" autoFocus placeholder="New garden name" value={name} onChange={(e) => setName(e.target.value)} style={{ width: 160, padding: '5px 8px' }} />
            <button className="btn primary small">Create</button>
            <button className="btn small ghost" type="button" onClick={() => setCreating(false)}>✕</button>
          </form>
        ) : (
          <button className="icon-btn" title="New garden (a separate index)" onClick={() => setCreating(true)}>＋</button>
        )}
        {garden && <button className="icon-btn" title="Delete this garden and everything in it" onClick={() => p.onDeleteCollection(garden.id)}>🗑</button>}
      </div>
      <div className="status" title={p.health?.llm_base_url}>
        <span className={`led ${p.health?.ollama_reachable ? '' : 'off'}`} />
        {p.health ? p.health.llm_model : 'connecting…'}
      </div>
      <button className="btn small" onClick={p.onOpenSettings}>⚙ Model</button>
      <button className="btn small" title="Switch theme" onClick={() => p.onTheme(p.theme === 'dark' ? 'light' : 'dark')}>{p.theme === 'dark' ? '☀' : '☾'}</button>
    </header>
  )
}
