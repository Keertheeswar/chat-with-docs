import { useState } from 'react'
import type { Conversation, Doc, Folder } from '../types'
import { KnowledgePicker } from './KnowledgePicker'
import { Orb } from './Orb'

interface Props {
  conversation: Conversation
  folders: Folder[]
  documents: Doc[]
  onStart: (title: string, folder_ids: string[], document_ids: string[]) => void
  onCancel: (() => void) | null
}

/** Step one of a chat: name it and tick the folders or files it may read. Nothing ticked means the whole garden. */
export function AgentSetup(p: Props) {
  const [title, setTitle] = useState(p.conversation.title)
  const [folderIds, setFolderIds] = useState<string[]>(p.conversation.folder_ids ?? [])
  const [documentIds, setDocumentIds] = useState<string[]>(p.conversation.document_ids ?? [])
  const picked = folderIds.length + documentIds.length
  return (
    <div className="setup">
      <div className="setup-card">
        <div className="row" style={{ gap: 14, marginBottom: 14 }}>
          <Orb />
          <div className="grow">
            <div className="eyebrow">Step 1 of 2 · Knowledge for this chat</div>
            <h2 style={{ margin: 0 }}>What may this agent read?</h2>
          </div>
        </div>
        <label className="small muted">Chat name</label>
        <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Leave policy questions" style={{ marginBottom: 14 }} />
        <div className="small muted" style={{ marginBottom: 8 }}>
          Tick whole folders (their sub-folders follow) or single files. Retrieval is then limited to those chunks only, so answers cannot leak in from the rest of the garden.
        </div>
        {p.documents.length === 0 ? (
          <div className="empty" style={{ height: 'auto', padding: 20 }}>No documents yet. Add some in the Knowledge Hub first.</div>
        ) : (
          <div className="setup-picker">
            <KnowledgePicker folderIds={folderIds} documentIds={documentIds} folders={p.folders} documents={p.documents}
              onChange={(f, d) => { setFolderIds(f); setDocumentIds(d) }} />
          </div>
        )}
        <div className="row" style={{ marginTop: 16, justifyContent: 'flex-end' }}>
          <span className="small muted grow">{picked ? `${folderIds.length} folder(s), ${documentIds.length} file(s) selected` : 'Nothing selected = the whole garden'}</span>
          {p.onCancel && <button className="btn" onClick={p.onCancel}>Back to chat</button>}
          <button className="btn primary" onClick={() => p.onStart(title.trim() || p.conversation.title, folderIds, documentIds)}>Start chatting →</button>
        </div>
      </div>
    </div>
  )
}
