// Thin typed client over the REST API. Streaming endpoints return server-sent events over a POST,
// which EventSource cannot do, so they are read with fetch + ReadableStream.

import { createParser, type EventSourceMessage } from 'eventsource-parser'
import type { AskEvent, Chunk, Collection, Conversation, Doc, DocumentMeta, EvalEvent, EvalRun, Facets, Folder, GoldenInfo, Health, Message, ModelsInfo, UISettings } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body)
    } catch {
      /* keep the status text */
    }
    throw new ApiError(response.status, detail)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

const json = (method: string, body: unknown, headers: Record<string, string> = {}): RequestInit => ({
  method,
  headers: { 'content-type': 'application/json', ...headers },
  body: JSON.stringify(body),
})

export const api = {
  health: () => request<Health>('/api/health'),
  models: () => request<ModelsInfo>('/api/models'),
  testModel: (base_url: string, model: string, apiKey: string) =>
    request<{ ok: boolean; error?: string; reply?: string; seconds?: number }>('/api/models/test', json('POST', { base_url, model }, keyHeader(apiKey))),

  collections: () => request<Collection[]>('/api/collections'),
  createCollection: (name: string) => request<Collection>('/api/collections', json('POST', { name })),
  deleteCollection: (id: string) => request<void>(`/api/collections/${id}`, { method: 'DELETE' }),

  documents: (collectionId: string) => request<Doc[]>(`/api/collections/${collectionId}/documents`),
  document: (id: string) => request<Doc>(`/api/documents/${id}`),
  chunks: (id: string) => request<Chunk[]>(`/api/documents/${id}/chunks`),
  updateMetadata: (id: string, metadata: DocumentMeta) => request<Doc>(`/api/documents/${id}`, json('PATCH', { metadata })),
  moveDocument: (id: string, folderId: string | null) => request<Doc>(`/api/documents/${id}`, json('PATCH', folderId ? { folder_id: folderId } : { move_to_root: true })),
  updateChunkMetadata: (id: string, metadata: DocumentMeta) => request<Chunk>(`/api/chunks/${id}`, json('PATCH', { metadata })),
  /** Chips for the chat composer; a scope narrows them to that chat's own knowledge. */
  facets: (collectionId: string, scope?: { folder_ids?: string[]; document_ids?: string[] }) => {
    const q = new URLSearchParams()
    if (scope?.folder_ids?.length) q.set('folder_ids', scope.folder_ids.join(','))
    if (scope?.document_ids?.length) q.set('document_ids', scope.document_ids.join(','))
    const qs = q.toString()
    return request<Facets>(`/api/collections/${collectionId}/facets${qs ? `?${qs}` : ''}`)
  },

  folders: (collectionId: string) => request<Folder[]>(`/api/collections/${collectionId}/folders`),
  createFolder: (collectionId: string, name: string, parentId: string | null, metadata: DocumentMeta) =>
    request<Folder>(`/api/collections/${collectionId}/folders`, json('POST', { name, parent_id: parentId, metadata })),
  updateFolder: (id: string, patch: { name?: string; metadata?: DocumentMeta; parent_id?: string | null }) =>
    request<Folder>(`/api/folders/${id}`, json('PATCH', patch.parent_id === null ? { ...patch, parent_id: undefined, move_to_root: true } : patch)),
  deleteFolder: (id: string) => request<void>(`/api/folders/${id}`, { method: 'DELETE' }),
  deleteDocument: (id: string) => request<void>(`/api/documents/${id}`, { method: 'DELETE' }),
  upload: (collectionId: string, file: File, fields: Record<string, string>) => {
    const form = new FormData()
    form.append('file', file)
    for (const [k, v] of Object.entries(fields)) form.append(k, v)
    return request<Doc & { ingest: { chunk_count: number; pii_counts: Record<string, number>; flagged_chunks: number; ocr_pages: number[]; warnings: string[]; seconds: number } }>(
      `/api/collections/${collectionId}/documents`,
      { method: 'POST', body: form },
    )
  },

  conversations: (collectionId: string) => request<Conversation[]>(`/api/collections/${collectionId}/conversations`),
  createConversation: (collectionId: string, scope: { document_ids?: string[]; folder_ids?: string[] } = {}) =>
    request<Conversation>(`/api/collections/${collectionId}/conversations`, json('POST', scope)),
  updateConversation: (id: string, patch: { title?: string; document_ids?: string[]; folder_ids?: string[] }) =>
    request<Conversation>(`/api/conversations/${id}`, json('PATCH', patch)),
  conversation: (id: string) => request<Conversation & { messages: Message[] }>(`/api/conversations/${id}`),
  deleteConversation: (id: string) => request<void>(`/api/conversations/${id}`, { method: 'DELETE' }),
  feedback: (messageId: string, feedback: number | null) => request<{ feedback: number | null }>(`/api/messages/${messageId}/feedback`, json('POST', { feedback })),

  golden: () => request<GoldenInfo[]>('/api/golden'),
  evalRuns: (collectionId: string) => request<EvalRun[]>(`/api/collections/${collectionId}/eval/runs`),
  evalRun: (id: string) => request<EvalRun>(`/api/eval/runs/${id}`),
}

function keyHeader(apiKey: string): Record<string, string> {
  return apiKey ? { 'x-llm-api-key': apiKey } : {}
}

export function llmBody(s: UISettings) {
  return {
    base_url: s.llm.provider === 'custom' ? s.llm.base_url : null,
    model: s.llm.model || null,
    temperature: s.llm.temperature,
    top_p: s.llm.top_p,
    top_k: s.llm.provider === 'ollama' ? s.llm.top_k : null,
    max_tokens: s.llm.max_tokens,
  }
}

export function retrievalBody(s: UISettings) {
  const filters: Record<string, unknown> = {}
  if (s.retrieval.filters.category) filters.category = s.retrieval.filters.category
  if (s.retrieval.filters.tags?.length) filters.tags = s.retrieval.filters.tags
  return { mode: s.retrieval.mode, top_k: s.retrieval.top_k, filters: Object.keys(filters).length ? filters : null }
}

type SSEHandler = (event: string, data: unknown) => void

/**
 * POST and read a text/event-stream response, calling onEvent for every event until the stream ends.
 * Parsing follows the SSE spec via eventsource-parser (multi-line data, comments, CRLF). A final event the server
 * did not terminate with a blank line is still dispatched: the stream's end is treated as that blank line.
 */
export async function stream(path: string, body: unknown, apiKey: string, onEvent: SSEHandler, signal?: AbortSignal): Promise<void> {
  const response = await fetch(path, { ...json('POST', body, keyHeader(apiKey)), signal })
  if (!response.ok || !response.body) {
    let detail = response.statusText
    try {
      detail = (await response.json()).detail ?? detail
    } catch {
      /* ignore */
    }
    throw new ApiError(response.status, String(detail))
  }
  const parser = createParser({
    onEvent: (event: EventSourceMessage) => onEvent(event.event ?? 'message', event.data ? JSON.parse(event.data) : {}),
  })
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    parser.feed(decoder.decode(value, { stream: true }))
  }
  parser.feed(decoder.decode() + '\n\n')
}

/** Ask a question; `onEvent` receives the typed stream events. The cast is the one place the wire format meets the types. */
export const ask = (conversationId: string, question: string, settings: UISettings, onEvent: (e: AskEvent) => void, signal?: AbortSignal) =>
  stream(`/api/conversations/${conversationId}/ask`, { question, retrieval: retrievalBody(settings), llm: llmBody(settings), reveal_pii: settings.reveal_pii }, settings.llm.api_key,
    (event, data) => onEvent({ event, data } as AskEvent), signal)

export const runEval = (collectionId: string, golden: string, settings: UISettings, onEvent: (e: EvalEvent) => void, signal?: AbortSignal) =>
  stream(`/api/collections/${collectionId}/eval`, { golden, retrieval: retrievalBody(settings), llm: llmBody(settings) }, settings.llm.api_key,
    (event, data) => onEvent({ event, data } as EvalEvent), signal)
