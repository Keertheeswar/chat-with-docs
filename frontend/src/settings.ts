import { useEffect, useState } from 'react'
import type { UISettings } from './types'

const KEY = 'docchat.settings.v2'

// Recommended values for grounded question answering: temperature 0 so the same question gives the same answer,
// top-p 0.9 to trim the long tail of unlikely words, five passages with hybrid retrieval. Each one is explained in the UI.
export const DEFAULT_SETTINGS: UISettings = {
  llm: { provider: 'ollama', base_url: 'https://api.openai.com/v1', model: '', api_key: '', temperature: 0, top_p: 0.9, top_k: null, max_tokens: 400 },
  retrieval: { mode: 'hybrid', top_k: 5, filters: {} },
  mask_pii_in_answer: true,
  theme: 'dark',
}

/** Settings persist in localStorage, except the API key, which only ever lives in memory for this tab. */
export function useSettings(): [UISettings, (update: (s: UISettings) => UISettings) => void] {
  const [settings, setSettings] = useState<UISettings>(() => {
    try {
      const raw = localStorage.getItem(KEY)
      if (!raw) return DEFAULT_SETTINGS
      const saved = JSON.parse(raw) as UISettings
      return { ...DEFAULT_SETTINGS, ...saved, llm: { ...DEFAULT_SETTINGS.llm, ...saved.llm, api_key: '' }, retrieval: { ...DEFAULT_SETTINGS.retrieval, ...saved.retrieval } }
    } catch {
      return DEFAULT_SETTINGS
    }
  })
  useEffect(() => {
    const { llm, ...rest } = settings
    localStorage.setItem(KEY, JSON.stringify({ ...rest, llm: { ...llm, api_key: '' } }))
  }, [settings])
  return [settings, (update) => setSettings((s) => update(s))]
}
