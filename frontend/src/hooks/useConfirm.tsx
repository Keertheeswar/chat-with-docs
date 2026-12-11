import { useCallback, useState, type ReactNode } from 'react'

type Pending = { text: string; resolve: (ok: boolean) => void }

/**
 * An in-app confirmation: `confirm(text)` resolves to true when the user clicks the destructive action.
 * Replaces window.confirm, which blocks the page, cannot be styled, and is suppressed by some browsers after a few uses.
 */
export function useConfirm(): { confirm: (text: string) => Promise<boolean>; dialog: ReactNode } {
  const [pending, setPending] = useState<Pending | null>(null)
  const confirm = useCallback((text: string) => new Promise<boolean>((resolve) => setPending({ text, resolve })), [])
  const answer = (ok: boolean) => {
    pending?.resolve(ok)
    setPending(null)
  }
  const dialog = pending ? (
    <div className="overlay" onClick={() => answer(false)}>
      <div className="dialog narrow" role="alertdialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <p style={{ margin: '0 0 16px' }}>{pending.text}</p>
        <div className="row" style={{ justifyContent: 'flex-end', gap: 8 }}>
          <button className="btn" onClick={() => answer(false)}>Cancel</button>
          <button className="btn danger" autoFocus onClick={() => answer(true)}>Delete</button>
        </div>
      </div>
    </div>
  ) : null
  return { confirm, dialog }
}
