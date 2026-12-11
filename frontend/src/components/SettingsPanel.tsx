import { useState } from 'react'
import { api } from '../api'
import type { Health, ModelsInfo, UISettings } from '../types'

interface Props {
  settings: UISettings
  onChange: (update: (s: UISettings) => UISettings) => void
  models: ModelsInfo | null
  health: Health | null
  compact?: boolean // inside the chat popover: tuning knobs only, no provider block
}

const Rec = ({ on }: { on: boolean }) => (on ? <span className="rec">recommended</span> : null)

export function SettingsPanel({ settings, onChange, models, health, compact = false }: Props) {
  const [test, setTest] = useState<string>('')
  const llm = settings.llm
  const r = settings.retrieval
  const setLLM = (patch: Partial<UISettings['llm']>) => onChange((s) => ({ ...s, llm: { ...s.llm, ...patch } }))
  const setRet = (patch: Partial<UISettings['retrieval']>) => onChange((s) => ({ ...s, retrieval: { ...s.retrieval, ...patch } }))

  async function runTest() {
    setTest('testing…')
    const base = llm.provider === 'custom' ? llm.base_url : (models?.default.base_url ?? '')
    const model = llm.model || models?.default.model || ''
    try {
      const res = await api.testModel(base, model, llm.api_key)
      setTest(res.ok ? `✓ ${model} replied "${res.reply}" in ${res.seconds}s` : `✗ ${res.error}`)
    } catch (e) {
      setTest(`✗ ${(e as Error).message}`)
    }
  }

  return (
    <div className={compact ? '' : 'ws-body'}>
      {!compact && <>
      <h4 className="lbl">Model</h4>
      <div className="seg" style={{ marginBottom: 10 }}>
        <button className={llm.provider === 'ollama' ? 'on' : ''} onClick={() => setLLM({ provider: 'ollama', model: '' })}>Local (Ollama)</button>
        <button className={llm.provider === 'custom' ? 'on' : ''} onClick={() => setLLM({ provider: 'custom' })}>Your API key</button>
      </div>
      {llm.provider === 'ollama' ? (
        <label className="field">
          <span className="lbl">Chat model</span>
          <select value={llm.model} onChange={(e) => setLLM({ model: e.target.value })}>
            <option value="">Server default ({models?.default.model ?? '…'})</option>
            {models?.ollama.map((m) => (
              <option key={m.name} value={m.name}>{m.name} · {m.size_gb} GB</option>
            ))}
          </select>
          <div className="why">Models installed on the local Ollama server. qwen2.5:3b is the default: on the 24-question golden set it scores the same as qwen2.5:7b (22/24) and answers four times faster on a CPU; gemma3:4b appended a spurious "not found" on the smoke test.</div>
        </label>
      ) : (
        <>
          <label className="field">
            <span className="lbl">OpenAI-compatible base URL</span>
            <input type="url" value={llm.base_url} onChange={(e) => setLLM({ base_url: e.target.value })} placeholder="https://api.openai.com/v1" />
            <div className="why">Any provider with a /v1/chat/completions endpoint: OpenAI, Groq, Together, Gemini's OpenAI endpoint, a remote Ollama.</div>
          </label>
          <label className="field">
            <span className="lbl">Model name</span>
            <input type="text" value={llm.model} onChange={(e) => setLLM({ model: e.target.value })} placeholder="gpt-4o-mini" />
          </label>
          <label className="field">
            <span className="lbl">API key</span>
            <input type="password" value={llm.api_key} onChange={(e) => setLLM({ api_key: e.target.value })} placeholder="sk-…" autoComplete="off" />
            <div className="why">Sent as a request header for each question only. Kept in this tab's memory, never stored on disk or in the server logs.</div>
          </label>
        </>
      )}
      <div className="row" style={{ marginBottom: 12 }}>
        <button className="btn small" onClick={runTest}>Test connection</button>
        <span className="small muted">{test}</span>
      </div>
      </>}

      <h4 className="lbl">Sampling</h4>
      <label className="field">
        <span className="lbl">Temperature <span>{llm.temperature} <Rec on={llm.temperature === 0} /></span></span>
        <input type="range" min={0} max={1} step={0.05} value={llm.temperature} onChange={(e) => setLLM({ temperature: Number(e.target.value) })} />
        <div className="why">How random the next token is. 0 makes the answer to the same question the same every time, which is what you want when the answer must come from the documents. Raise it only for more varied wording.</div>
      </label>
      <label className="field">
        <span className="lbl">Top-p <span>{llm.top_p} <Rec on={llm.top_p === 0.9} /></span></span>
        <input type="range" min={0.1} max={1} step={0.05} value={llm.top_p} onChange={(e) => setLLM({ top_p: Number(e.target.value) })} />
        <div className="why">Nucleus sampling: only tokens whose cumulative probability reaches top-p are considered. 0.9 trims the long tail of unlikely words without flattening the answer.</div>
      </label>
      {llm.provider === 'ollama' && (
        <label className="field">
          <span className="lbl">Top-k sampling <span>{llm.top_k ?? 'model default'}</span></span>
          <input type="range" min={0} max={100} step={5} value={llm.top_k ?? 0} onChange={(e) => setLLM({ top_k: Number(e.target.value) === 0 ? null : Number(e.target.value) })} />
          <div className="why">Only the k most likely tokens are sampled. Ollama-only: the OpenAI API has no such parameter, so it is hidden for hosted providers. Not the same as retrieval top-k below.</div>
        </label>
      )}
      <label className="field">
        <span className="lbl">Max answer tokens <span>{llm.max_tokens}</span></span>
        <input type="range" min={100} max={2000} step={50} value={llm.max_tokens} onChange={(e) => setLLM({ max_tokens: Number(e.target.value) })} />
        <div className="why">Hard cap on the answer length. Bounds the cost of a model that rambles, and the wait on a CPU.</div>
      </label>

      <h4 className="lbl" style={{ marginTop: 8 }}>Retrieval</h4>
      <div className="seg" style={{ marginBottom: 6 }}>
        {(['hybrid', 'vector', 'keyword'] as const).map((m) => (
          <button key={m} className={r.mode === m ? 'on' : ''} onClick={() => setRet({ mode: m })}>{m}</button>
        ))}
      </div> <Rec on={r.mode === 'hybrid'} />
      <div className="why" style={{ marginBottom: 12 }}>
        {r.mode === 'hybrid' && 'Vector similarity and BM25 keyword search, merged with reciprocal rank fusion. Embeddings catch paraphrases ("time off" ≈ "leave"); BM25 catches exact codes, amounts and names. Default.'}
        {r.mode === 'vector' && 'Embedding similarity only. Good for paraphrased questions; weak on product codes and exact numbers.'}
        {r.mode === 'keyword' && 'BM25 keyword search only. Exact terms only; a paraphrase that shares no words with the passage will miss.'}
      </div>
      <label className="field">
        <span className="lbl">Retrieval top-k <span>{r.top_k} passages <Rec on={r.top_k === 5} /></span></span>
        <input type="range" min={1} max={12} step={1} value={r.top_k} onChange={(e) => setRet({ top_k: Number(e.target.value) })} />
        <div className="why">How many passages the model is shown. More raises recall for multi-part questions but adds noise and latency; the context budget ({health?.defaults.context_budget_chars ?? 6000} chars) caps the total anyway.</div>
      </label>
      <label className="toggle">
        <input type="checkbox" checked={settings.reveal_pii} onChange={(e) => onChange((s) => ({ ...s, reveal_pii: e.target.checked }))} />
        <span>
          Show the real values behind redacted personal data
          <div className="why">Emails, phone numbers, Aadhaar, PAN, card numbers and IPs are replaced by placeholders such as [EMAIL_3fa2c1] before indexing, and the originals are kept in a vault. The model only ever sees the placeholder; with this on, the placeholders it copies into the answer and the cited passages are swapped back for the real values on their way to the screen. Off: they stay as [EMAIL], and the reply is scanned once more.</div>
        </span>
      </label>
      <div className="small muted" style={{ marginTop: 10 }}>
        Relevance gate: if the best passage's cosine similarity is below {health?.defaults.min_relevance ?? 0.35}, the assistant answers "not found" without calling the model. History sent: last {health?.defaults.history_turns ?? 4} turns.
      </div>
    </div>
  )
}
