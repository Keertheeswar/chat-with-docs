import type { ReactNode } from 'react'
import type { Conversation, Doc, Folder } from '../types'

interface Props {
  conversation: Conversation
  folders: Folder[]
  documents: Doc[]
  onChange: (folder_ids: string[], document_ids: string[]) => void
}

/** Which knowledge this chat may use: whole folders (sub-folders included) and/or single documents. Nothing ticked = everything. */
export function KnowledgePicker({ conversation, folders, documents, onChange }: Props) {
  const fids = new Set(conversation.folder_ids ?? [])
  const dids = new Set(conversation.document_ids ?? [])
  const toggleFolder = (id: string) => { const s = new Set(fids); s.has(id) ? s.delete(id) : s.add(id); onChange(Array.from(s), Array.from(dids)) }
  const toggleDoc = (id: string) => { const s = new Set(dids); s.has(id) ? s.delete(id) : s.add(id); onChange(Array.from(fids), Array.from(s)) }
  const covered = (doc: Doc) => { // a document already inside a ticked folder (or one of its ancestors)
    let id = doc.folder_id
    const seen = new Set<string>()
    while (id && !seen.has(id)) { if (fids.has(id)) return true; seen.add(id); id = folders.find((f) => f.id === id)?.parent_id ?? null }
    return false
  }
  const render = (parentId: string | null, depth: number): ReactNode[] => [
    ...folders.filter((f) => (f.parent_id ?? null) === parentId).flatMap((f) => [
      <label key={f.id} className="pick-row" style={{ paddingLeft: 8 + depth * 18 }}>
        <input type="checkbox" checked={fids.has(f.id)} onChange={() => toggleFolder(f.id)} />
        <span>📁</span><span className="name ellipsis grow">{f.name}</span><span className="small muted" style={{ whiteSpace: 'nowrap' }}>{f.document_count} docs</span>
      </label>,
      ...render(f.id, depth + 1),
    ]),
    ...documents.filter((d) => (d.folder_id ?? null) === parentId).map((d) => (
      <label key={d.id} className="pick-row" style={{ paddingLeft: 8 + depth * 18 + 18, opacity: covered(d) ? 0.6 : 1 }}>
        <input type="checkbox" checked={dids.has(d.id) || covered(d)} disabled={covered(d)} onChange={() => toggleDoc(d.id)} />
        <span className="name ellipsis grow">{d.title || d.filename}</span><span className="small muted" style={{ whiteSpace: 'nowrap' }}>{d.chunk_count} chunks</span>
      </label>
    )),
  ]
  const scoped = fids.size + dids.size > 0
  return (
    <div>
      <div className="row" style={{ marginBottom: 8 }}>
        <span className="small muted grow">{scoped ? `This chat searches ${fids.size} folder${fids.size === 1 ? '' : 's'} and ${dids.size} document${dids.size === 1 ? '' : 's'}.` : 'Nothing ticked: this chat searches the whole garden.'}</span>
        {scoped && <button className="btn small ghost" onClick={() => onChange([], [])}>Use everything</button>}
      </div>
      {render(null, 0)}
    </div>
  )
}
