import { useCallback, useEffect, useRef, useState } from 'react'

export interface Toast {
  text: string
  error: boolean
}

/** One toast at a time. A new message replaces the old one and its timer; the timer is cleared on unmount. */
export function useToast() {
  const [toast, setToast] = useState<Toast | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const notify = useCallback((text: string, error = false) => {
    if (timer.current) clearTimeout(timer.current)
    setToast({ text, error })
    timer.current = setTimeout(() => setToast(null), error ? 6000 : 3000)
  }, [])
  const fail = useCallback((e: unknown) => notify((e as Error).message || String(e), true), [notify])
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current) }, [])
  return { toast, notify, fail }
}
