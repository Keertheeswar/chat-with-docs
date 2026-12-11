import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { ask } from '../api'
import type { Message, Trace, UISettings } from '../types'

interface Live {
  user: Message
  assistant: Message
  abort: AbortController
}

interface Options {
  /** The chat on screen; events are mirrored into `setMessages` only while their chat is this one. */
  currentConversationId: string | null
  setMessages: Dispatch<SetStateAction<Message[]>>
  /** The server assigned ids to the pending messages of the open chat. */
  onStarted: (assistantId: string) => void
  /** An answer finished (or failed, or was stopped) for the given chat. */
  onFinished: (conversationId: string) => void
}

/**
 * Answers in flight, by chat. An answer keeps streaming after the user opens another chat: every event lands in its
 * entry here and is mirrored to the screen only while its chat is the open one. The server saves the answer only when
 * it is complete, so until then this map is the only place the partial answer exists.
 */
export function useLiveAnswers({ currentConversationId, setMessages, onStarted, onFinished }: Options) {
  const live = useRef(new Map<string, Live>())
  const [liveIds, setLiveIds] = useState<string[]>([])
  const current = useRef(currentConversationId)
  useEffect(() => { current.current = currentConversationId }, [currentConversationId])
  const callbacks = useRef({ onStarted, onFinished })
  useEffect(() => { callbacks.current = { onStarted, onFinished } }, [onStarted, onFinished])

  /** The pending user and assistant messages of a chat, to lay over what the server has saved so far. */
  const overlay = useCallback((conversationId: string, saved: Message[]): Message[] => {
    const entry = live.current.get(conversationId)
    if (!entry) return saved
    return [...saved.filter((m) => m.id !== entry.user.id && m.id !== entry.assistant.id), entry.user, entry.assistant]
  }, [])

  const stop = useCallback((conversationId: string) => live.current.get(conversationId)?.abort.abort(), [])
  const isLive = useCallback((conversationId: string | null) => conversationId !== null && liveIds.includes(conversationId), [liveIds])

  const send = useCallback(async (conversationId: string, question: string, settings: UISettings) => {
    if (live.current.has(conversationId)) return
    const user: Message = {
      id: `pending-user-${conversationId}`, conversation_id: conversationId, role: 'user', content: question,
      sources: [], trace: {} as Trace, settings: {}, feedback: null, created_at: new Date().toISOString(),
    }
    const assistant: Message = { ...user, id: `pending-assistant-${conversationId}`, role: 'assistant', content: '', streaming: true, stages: [] }
    const entry: Live = { user, assistant, abort: new AbortController() }
    live.current.set(conversationId, entry)
    setLiveIds((ids) => [...ids, conversationId])
    setMessages((ms) => [...ms, user, assistant])
    const onScreen = () => current.current === conversationId
    const show = (prevId: string, next: Message) => { if (onScreen()) setMessages((ms) => ms.map((m) => (m.id === prevId ? next : m))) }
    const patch = (update: (m: Message) => Message) => { const prev = entry.assistant; entry.assistant = update(prev); show(prev.id, entry.assistant) }
    try {
      await ask(conversationId, question, settings, (e) => {
        switch (e.event) {
          case 'start': {
            const prevUser = entry.user
            entry.user = { ...prevUser, id: e.data.user_message_id }
            show(prevUser.id, entry.user)
            patch((m) => ({ ...m, id: e.data.assistant_message_id }))
            if (onScreen()) callbacks.current.onStarted(e.data.assistant_message_id)
            break
          }
          case 'stage': patch((m) => ({ ...m, stages: [...(m.stages ?? []), e.data] })); break
          case 'sources': patch((m) => ({ ...m, sources: e.data.sources })); break
          case 'token': patch((m) => ({ ...m, content: m.content + e.data.text })); break
          case 'done': patch(() => ({ ...e.data.message, streaming: false })); break
          case 'error': patch((m) => ({ ...m, streaming: false, error: e.data.message })); break
        }
      }, entry.abort.signal)
    } catch (err) {
      if ((err as Error).name === 'AbortError') patch((m) => ({ ...m, streaming: false, content: m.content || '(stopped)' }))
      else patch((m) => ({ ...m, streaming: false, error: (err as Error).message }))
    }
    live.current.delete(conversationId)
    setLiveIds((ids) => ids.filter((i) => i !== conversationId))
    callbacks.current.onFinished(conversationId)
  }, [setMessages])

  return { liveIds, isLive, send, stop, overlay }
}
