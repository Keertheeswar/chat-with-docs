import { afterEach, describe, expect, it, vi } from 'vitest'
import { stream } from './api'

function sseResponse(parts: string[], status = 200): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const part of parts) controller.enqueue(encoder.encode(part))
      controller.close()
    },
  })
  return new Response(body, { status, headers: { 'content-type': 'text/event-stream' } })
}

describe('stream', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('dispatches events split across chunks, multi-line data, comments, and a final event without a blank line', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => sseResponse([
      'event: start\ndata: {"a":', '1}\n\n',
      ': keep-alive comment\n',
      'event: token\ndata: {"text":\ndata: "two lines"}\n\n',
      'event: done\ndata: {"ok":true}',
    ])))
    const seen: [string, unknown][] = []
    await stream('/api/x', {}, '', (event, data) => seen.push([event, data]))
    expect(seen).toEqual([
      ['start', { a: 1 }],
      ['token', { text: 'two lines' }],
      ['done', { ok: true }],
    ])
  })

  it('throws an ApiError with the server detail when the request is refused', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'conversation not found' }), { status: 404 })))
    await expect(stream('/api/x', {}, '', () => undefined)).rejects.toMatchObject({ status: 404, message: 'conversation not found' })
  })

  it('sends the api key as a header and the body as JSON', async () => {
    const fetchMock = vi.fn(async () => sseResponse(['event: done\ndata: {}\n\n']))
    vi.stubGlobal('fetch', fetchMock)
    await stream('/api/x', { q: 1 }, 'secret', () => undefined)
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(init.method).toBe('POST')
    expect((init.headers as Record<string, string>)['x-llm-api-key']).toBe('secret')
    expect(init.body).toBe('{"q":1}')
  })
})
