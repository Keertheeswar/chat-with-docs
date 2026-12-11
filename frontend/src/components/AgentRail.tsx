import type { Conversation } from '../types'
import { when } from '../format'

interface Props {
  conversations: Conversation[]
  conversationId: string | null
  liveIds: string[] // chats with an answer still streaming, shown with a pulse so a switch away does not look like a loss
  onSelect: (id: string) => void
  onNew: () => void
  onDelete: (id: string) => void
}

/** The slim list of chats on the left of the RAG Agents screen. */
export function AgentRail(p: Props) {
  return (
    <aside className="rail">
      <button className="btn primary" style={{ margin: 12, marginBottom: 6 }} onClick={p.onNew}>＋ New agent chat</button>
      <div className="nav-title">Chats · {p.conversations.length}</div>
      <div className="rail-list">
        {p.conversations.length === 0 && <div className="small muted" style={{ padding: '6px 14px' }}>No chats yet.</div>}
        {p.conversations.map((c) => (
          <div key={c.id} className={`chat-item ${c.id === p.conversationId ? 'active' : ''}`} onClick={() => p.onSelect(c.id)}>
            <div className="grow" style={{ minWidth: 0 }}>
              <div className="name ellipsis">{c.title}</div>
              <div className="sub">
                {p.liveIds.includes(c.id) ? <span className="live-dot">● answering…</span> : <>{c.message_count} msgs</>} · {(c.folder_ids?.length || c.document_ids?.length) ? 'scoped' : 'whole garden'} · {when(c.updated_at)}
              </div>
            </div>
            <button className="icon-btn x" title="Delete chat" onClick={(e) => { e.stopPropagation(); p.onDelete(c.id) }}>✕</button>
          </div>
        ))}
      </div>
    </aside>
  )
}
