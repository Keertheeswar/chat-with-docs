import { useEffect, useRef, useState } from 'react'
import { api, runEval } from '../api'
import type { EvalMetrics, EvalResult, EvalRun, GoldenInfo, UISettings } from '../types'
import { pct, when } from '../format'

interface Props {
  collectionId: string
  settings: UISettings
  onError: (message: string) => void
}

export function EvalView({ collectionId, settings, onError }: Props) {
  const [goldens, setGoldens] = useState<GoldenInfo[]>([])
  const [golden, setGolden] = useState('')
  const [runs, setRuns] = useState<EvalRun[]>([])
  const [running, setRunning] = useState(false)
  const [progress, setProgress] = useState<{ done: number; total: number }>({ done: 0, total: 0 })
  const [results, setResults] = useState<EvalResult[]>([])
  const [metrics, setMetrics] = useState<EvalMetrics | null>(null)
  const [selected, setSelected] = useState<EvalRun | null>(null)
  const abort = useRef<AbortController | null>(null)

  useEffect(() => {
    api.golden().then((g) => { setGoldens(g); if (g[0] && !golden) setGolden(g[0].name) }).catch((e) => onError(e.message))
    api.evalRuns(collectionId).then(setRuns).catch((e) => onError(e.message))
  }, [collectionId])

  async function start() {
    setRunning(true)
    setResults([])
    setMetrics(null)
    setSelected(null)
    abort.current = new AbortController()
    try {
      await runEval(collectionId, golden, settings, (event, data) => {
        if (event === 'start') setProgress({ done: 0, total: data.questions as number })
        else if (event === 'result') {
          setResults((r) => [...r, data.result as EvalResult])
          setProgress((p) => ({ ...p, done: data.index as number }))
        } else if (event === 'done') {
          const run = data.run as EvalRun
          setMetrics(run.metrics)
          setRuns((rs) => [run, ...rs])
        } else if (event === 'error') onError(String(data.message))
      }, abort.current.signal)
    } catch (e) {
      if ((e as Error).name !== 'AbortError') onError((e as Error).message)
    }
    setRunning(false)
  }

  async function openRun(id: string) {
    try {
      const run = await api.evalRun(id)
      setSelected(run)
      setResults(run.results ?? [])
      setMetrics(run.metrics)
    } catch (e) {
      onError((e as Error).message)
    }
  }

  const info = goldens.find((g) => g.name === golden)
  return (
    <>
      <div className="ws-head"><h2>Evaluation</h2></div>
      <div className="ws-body">
        <div className="card">
          <h3>Golden-set evaluation</h3>
          <div className="small muted" style={{ marginBottom: 10 }}>
            Every question's expected facts are written in the sample documents, so correctness is known. The score is deterministic (no LLM judge): a question is correct when all expected facts appear in the answer, an expected source is cited, nothing forbidden leaks, and unanswerable questions are refused. Run it with different settings to compare them.
          </div>
          <div className="row">
            <select value={golden} onChange={(e) => setGolden(e.target.value)} style={{ maxWidth: 320 }}>
              {goldens.map((g) => <option key={g.name} value={g.name}>{g.name} · {g.questions} questions</option>)}
            </select>
            {running ? (
              <button className="btn" onClick={() => abort.current?.abort()}>Stop</button>
            ) : (
              <button className="btn primary" onClick={start} disabled={!golden}>Run with current settings</button>
            )}
            <span className="small muted">{settings.retrieval.mode} · top-k {settings.retrieval.top_k} · {settings.llm.model || 'default model'} · temp {settings.llm.temperature}</span>
          </div>
          {info?.description && <div className="small muted" style={{ marginTop: 8 }}>{info.description}</div>}
          {running && (
            <>
              <div className="progress"><div style={{ width: `${progress.total ? (100 * progress.done) / progress.total : 0}%` }} /></div>
              <div className="small muted">{progress.done} / {progress.total} questions (a CPU model needs 10–40 s each)</div>
            </>
          )}
        </div>

        {metrics && (
          <div className="tiles">
            <Tile k="Accuracy" v={pct(metrics.accuracy_pct)} />
            <Tile k="Fact recall" v={pct(metrics.fact_recall_pct)} />
            <Tile k="Citation hit" v={pct(metrics.citation_hit_pct)} />
            <Tile k="Refusal accuracy" v={pct(metrics.refusal_accuracy_pct)} />
            <Tile k="False refusals" v={pct(metrics.false_refusal_pct)} />
            <Tile k="Leaks" v={String(metrics.leaks)} />
            <Tile k="Avg seconds" v={String(metrics.avg_seconds ?? '-')} />
          </div>
        )}
        {metrics && Object.keys(metrics.by_tag).length > 0 && (
          <div className="card">
            <h3>By tag</h3>
            <div className="row wrap">
              {Object.entries(metrics.by_tag).map(([tag, v]) => (
                <span key={tag} className={`badge ${v.accuracy_pct === 100 ? 'ok' : v.accuracy_pct >= 50 ? 'warn' : 'bad'}`}>{tag}: {v.accuracy_pct}% ({v.n})</span>
              ))}
            </div>
          </div>
        )}
        {results.length > 0 && (
          <div className="card">
            <h3>Questions {selected ? <span className="mono">({selected.id}, {when(selected.created_at)})</span> : null}</h3>
            <table className="table">
              <thead><tr><th>#</th><th>Question</th><th>Result</th><th>Facts</th><th>Cited</th><th>s</th><th>Answer</th></tr></thead>
              <tbody>
                {results.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">{r.id}</td>
                    <td>{r.question}<div className="small muted">{r.tags.join(', ')}{r.answerable ? '' : ' · unanswerable'}</div></td>
                    <td>{r.correct ? <span className="badge ok">correct</span> : <span className="badge bad">miss</span>}{r.leaked?.length ? <div className="small" style={{ color: 'var(--bad)' }}>leaked: {r.leaked.join(', ')}</div> : null}</td>
                    <td>{r.facts_found}/{r.facts_total}{r.missing_facts.length > 0 && <div className="small muted">missing: {r.missing_facts.map((m) => (Array.isArray(m) ? m.join('|') : m)).join('; ')}</div>}</td>
                    <td className="small">{r.cited_files.join(', ') || '-'}{!r.source_hit && r.answerable ? <div style={{ color: 'var(--bad)' }}>expected {r.expected_sources.join(', ')}</div> : null}</td>
                    <td>{r.seconds}</td>
                    <td className="small" style={{ maxWidth: 360 }}>{r.answer}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {runs.length > 0 && (
          <div className="card">
            <h3>Previous runs on this collection <span className="muted small" style={{ fontWeight: 400 }}>compare settings side by side</span></h3>
            <table className="table">
              <thead><tr><th>When</th><th>Golden</th><th>Mode</th><th>Top-k</th><th>Model</th><th>Temp</th><th>Accuracy</th><th>Fact recall</th><th>Citations</th><th>Refusal</th><th>Leaks</th><th>Avg s</th></tr></thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id} onClick={() => openRun(r.id)} style={{ cursor: 'pointer' }}>
                    <td>{when(r.created_at)}</td>
                    <td>{r.golden_name}</td>
                    <td>{String(r.settings.retrieval.mode)}</td>
                    <td>{String(r.settings.retrieval.top_k)}</td>
                    <td>{String(r.settings.llm.model)}</td>
                    <td>{String(r.settings.llm.temperature)}</td>
                    <td><b>{pct(r.metrics.accuracy_pct)}</b></td>
                    <td>{pct(r.metrics.fact_recall_pct)}</td>
                    <td>{pct(r.metrics.citation_hit_pct)}</td>
                    <td>{pct(r.metrics.refusal_accuracy_pct)}</td>
                    <td>{r.metrics.leaks}</td>
                    <td>{r.metrics.avg_seconds ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}

function Tile({ k, v }: { k: string; v: string }) {
  return <div className="tile"><div className="v">{v}</div><div className="k">{k}</div></div>
}
