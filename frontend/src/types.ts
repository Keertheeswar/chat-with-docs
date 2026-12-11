// Shapes returned by the API. Kept in one file so the backend's JSON and the UI's expectations are reviewed together.

export interface Collection {
  id: string
  name: string
  embedding_model: string
  created_at: string
  document_count: number
  chunk_count: number
}

export interface DocumentMeta {
  title?: string
  category?: string
  date?: string
  tags?: string[]
  [key: string]: string | string[] | undefined
}

export interface Doc {
  id: string
  collection_id: string
  filename: string
  title: string
  content_type: string
  size_bytes: number
  strategy: string
  chunk_size: number
  overlap: number
  pii_masked: boolean
  pii_counts: Record<string, number>
  metadata: DocumentMeta
  pages: number | null
  ocr_pages: number[]
  chunk_count: number
  flagged_chunks: number
  warnings: string[]
  status: string
  error: string
  created_at: string
  folder_id: string | null
}

export interface Chunk {
  id: string
  document_id: string
  ordinal: number
  page: number | null
  section: string
  kind: string
  ocr: boolean
  flagged: boolean
  text: string
  token_estimate: number
  metadata: DocumentMeta
}

export interface Folder {
  id: string
  collection_id: string
  parent_id: string | null
  name: string
  metadata: DocumentMeta
  created_at: string
  document_count: number
}

export interface Facets {
  categories: { value: string; chunks: number }[]
  tags: { value: string; chunks: number }[]
  keys: string[]
}

/** One retrieval stage reported by the server while a question is being answered. */
export interface Stage {
  name: string
  ms?: number
  detail?: string
  done: boolean
}

export interface Source {
  n: number
  chunk_id: string
  document_id: string
  filename: string
  title: string
  page: number | null
  section: string
  kind: string
  text: string
  score: number
  why: string
  flagged: boolean
  cited: boolean
}

export interface Trace {
  timings_ms: Record<string, number>
  retrieval: Record<string, unknown>
  llm: Record<string, unknown>
  injection_in_question?: string[]
  candidates?: number
  context_chars?: number
  prompt_chars?: number
  best_similarity?: number | null
  refused_by?: string | null
  citations_removed?: number
  model_cited?: number[]  // the passages the model itself cited, before the citation check
  citation_check?: { added: number; corrected: number }  // sentences the check gave a citation, or moved one
  follow_up?: { resolved: string | null; passages_added: number }  // second search for a thing named by description
  pii_masked_in_answer?: Record<string, number>
  error?: string  // the model did not answer; the content says so and the pair is left out of later history
}

export interface Message {
  id: string
  conversation_id: string
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
  trace: Trace
  settings: Record<string, unknown>
  feedback: number | null
  created_at: string
  streaming?: boolean
  stages?: Stage[]
  error?: string
}

export interface Conversation {
  id: string
  collection_id: string
  title: string
  created_at: string
  updated_at: string
  document_ids: string[]
  folder_ids: string[]
  message_count?: number
  messages?: Message[]
}

export interface Health {
  status: string
  version: string
  llm_base_url: string
  llm_model: string
  embedding_model: string
  ollama_reachable: boolean
  ocr_available: boolean
  strategies: string[]
  retrieval_modes: string[]
  defaults: { context_budget_chars: number; min_relevance: number; history_turns: number; max_upload_mb: number }
}

export interface OllamaModel {
  name: string
  size_gb: number
  family: string
}

export interface ModelsInfo {
  default: { base_url: string; model: string }
  ollama: OllamaModel[]
}

export interface GoldenInfo {
  name: string
  description: string
  questions: number
  file: string
}

export interface EvalResult {
  id: string
  question: string
  answerable: boolean
  tags: string[]
  answer: string
  refused: boolean
  facts_total: number
  facts_found: number
  missing_facts: (string | string[])[]
  cited_files: string[]
  expected_sources: string[]
  source_hit: boolean
  leaked: string[]
  correct: boolean
  seconds: number
}

export interface EvalMetrics {
  questions: number
  accuracy_pct: number | null
  answerable_accuracy_pct: number | null
  fact_recall_pct: number | null
  citation_hit_pct: number | null
  false_refusal_pct: number | null
  refusal_accuracy_pct: number | null
  leaks: number
  avg_seconds: number | null
  by_tag: Record<string, { n: number; accuracy_pct: number }>
}

export interface EvalRun {
  id: string
  collection_id: string
  golden_name: string
  settings: { golden: string; retrieval: Record<string, unknown>; llm: Record<string, unknown> }
  metrics: EvalMetrics
  results?: EvalResult[]
  created_at: string
}

/** The events of one answer stream, as the server sends them (see `api.py` ask and `answer.py`). */
export type AskEvent =
  | { event: 'start'; data: { user_message_id: string; assistant_message_id: string } }
  | { event: 'stage'; data: Stage }
  | { event: 'sources'; data: { sources: Source[] } }
  | { event: 'token'; data: { text: string } }
  | { event: 'done'; data: { answer: string; sources: Source[]; trace: Trace; refused: boolean; message: Message } }
  | { event: 'error'; data: { message: string; assistant_message?: Message } }

/** The events of one evaluation run. */
export type EvalEvent =
  | { event: 'start'; data: { questions: number } }
  | { event: 'result'; data: { index: number; result: EvalResult } }
  | { event: 'done'; data: { run: EvalRun } }
  | { event: 'error'; data: { message: string } }

// Settings chosen in the UI. The API key lives in memory only: it is sent as a header and never persisted.
export interface LLMChoice {
  provider: 'ollama' | 'custom'
  base_url: string
  model: string
  api_key: string
  temperature: number
  top_p: number
  top_k: number | null
  max_tokens: number
}

export interface RetrievalChoice {
  mode: 'hybrid' | 'vector' | 'keyword'
  top_k: number
  filters: { category?: string; tags?: string[] }
}

export interface UISettings {
  llm: LLMChoice
  retrieval: RetrievalChoice
  /** Swap the placeholders the model copied back for the uploaded values; off keeps them as [EMAIL]. */
  reveal_pii: boolean
  theme: 'dark' | 'light'
}
