import { useState } from 'react'
import type { DocumentMeta, Folder } from '../types'
import { MetadataEditor } from './MetadataEditor'

interface Props {
  folders: Folder[]
  folder?: Folder | null // editing an existing folder
  parentId?: string | null // default parent when creating
  onClose: () => void
  onSave: (name: string, parentId: string | null, metadata: DocumentMeta) => Promise<void>
}

export function FolderDialog({ folders, folder, parentId, onClose, onSave }: Props) {
  const [name, setName] = useState(folder?.name ?? '')
  const [parent, setParent] = useState<string>(folder?.parent_id ?? parentId ?? '')
  const [meta, setMeta] = useState<DocumentMeta>(folder?.metadata ?? {})
  const [busy, setBusy] = useState(false)
  const options = folders.filter((f) => f.id !== folder?.id)
  return (
    <div className="overlay" onClick={onClose}>
      <div className="dialog narrow" onClick={(e) => e.stopPropagation()}>
        <h2>{folder ? 'Edit folder' : 'New folder'}</h2>
        <label className="field"><span className="lbl">Name</span><input type="text" autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. HR policies" /></label>
        <label className="field">
          <span className="lbl">Inside</span>
          <select value={parent} onChange={(e) => setParent(e.target.value)}>
            <option value="">Top level of the garden</option>
            {options.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </label>
        <div className="lbl">Folder metadata <span className="muted" style={{ fontWeight: 400 }}>inherited by every document and chunk inside</span></div>
        <MetadataEditor value={meta} onChange={setMeta} compact />
        <div className="row" style={{ justifyContent: 'flex-end', marginTop: 16 }}>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn primary" disabled={!name.trim() || busy} onClick={async () => { setBusy(true); try { await onSave(name.trim(), parent || null, meta); onClose() } finally { setBusy(false) } }}>
            {busy ? 'Saving…' : folder ? 'Save' : 'Create folder'}
          </button>
        </div>
      </div>
    </div>
  )
}
