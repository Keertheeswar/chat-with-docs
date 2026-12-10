import { useState } from 'react'
import type { DocumentMeta } from '../types'

interface Props {
  value: DocumentMeta
  onChange: (meta: DocumentMeta) => void
  showTitle?: boolean
  compact?: boolean
}

const RESERVED = ['title', 'category', 'date', 'tags']

/** One editor for every level: folder, document and chunk share the same flat metadata shape. */
export function MetadataEditor({ value, onChange, showTitle = false, compact = false }: Props) {
  const [k, setK] = useState('')
  const [v, setV] = useState('')
  const custom = Object.entries(value).filter(([key]) => !RESERVED.includes(key))
  const set = (patch: DocumentMeta) => onChange({ ...value, ...patch })
  return (
    <div>
      <div className="grid2">
        {showTitle && <label className="field"><span className="lbl">Title</span><input type="text" value={value.title ?? ''} onChange={(e) => set({ title: e.target.value })} /></label>}
        <label className="field"><span className="lbl">Category</span><input type="text" placeholder="e.g. HR" value={value.category ?? ''} onChange={(e) => set({ category: e.target.value })} /></label>
        <label className="field"><span className="lbl">Tags <span className="muted">comma separated</span></span><input type="text" placeholder="policy, leave" value={(value.tags ?? []).join(', ')} onChange={(e) => set({ tags: e.target.value.split(',').map((t) => t.trim()).filter(Boolean) })} /></label>
        {!compact && <label className="field"><span className="lbl">Date</span><input type="text" placeholder="2026-04-01" value={value.date ?? ''} onChange={(e) => set({ date: e.target.value })} /></label>}
      </div>
      {custom.map(([key, val]) => (
        <div className="row" key={key} style={{ marginBottom: 6 }}>
          <span className="badge">{key}</span>
          <input type="text" value={String(val)} onChange={(e) => set({ [key]: e.target.value })} />
          <button className="icon-btn" title="Remove" onClick={() => { const m = { ...value }; delete m[key]; onChange(m) }}>✕</button>
        </div>
      ))}
      <div className="row">
        <input type="text" placeholder="custom key" value={k} onChange={(e) => setK(e.target.value)} />
        <input type="text" placeholder="value" value={v} onChange={(e) => setV(e.target.value)} />
        <button className="btn small" disabled={!k.trim() || !v.trim()} onClick={() => { set({ [k.trim().toLowerCase()]: v.trim() }); setK(''); setV('') }}>Add</button>
      </div>
    </div>
  )
}

/** Short read-only rendering: "HR · #policy #leave · region=IN". */
export function MetaChips({ meta, inherited }: { meta: DocumentMeta; inherited?: DocumentMeta }) {
  const items: { text: string; own: boolean }[] = []
  const all = { ...(inherited ?? {}), ...meta, tags: Array.from(new Set([...(inherited?.tags ?? []), ...(meta.tags ?? [])])) }
  if (all.category) items.push({ text: String(all.category), own: meta.category !== undefined })
  for (const t of all.tags) items.push({ text: `#${t}`, own: (meta.tags ?? []).includes(t) })
  for (const [k, v] of Object.entries(all)) if (!RESERVED.includes(k) && v) items.push({ text: `${k}=${v}`, own: meta[k] !== undefined })
  if (!items.length) return null
  return (
    <span className="row wrap" style={{ gap: 4 }}>
      {items.map((i, n) => <span key={n} className={`badge ${i.own ? 'accent' : ''}`} title={i.own ? 'set here' : 'inherited from the folder'}>{i.text}</span>)}
    </span>
  )
}
