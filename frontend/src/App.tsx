import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ask } from './api'
import { useSettings } from './settings'
import { ChatView } from './components/ChatView'
import { DocumentView } from './components/DocumentView'
import { EvalView } from './components/EvalView'
import { SettingsPanel } from './components/SettingsPanel'
import { Sidebar } from './components/Sidebar'
import { SourcesPanel } from './components/SourcesPanel'
import { UploadDialog, type UploadFields } from './components/UploadDialog'
import type { Collection, Conversation, Doc, Health, Message, ModelsInfo, Source, Trace } from './types'

type View = { kind: 'chat' } | { kind: 'document'; id: string } | { kind: 'eval' }

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [models, setModels] = useState<ModelsInfo | null>(null)
  const [collections, setCollections] = useState<Collection[]>([])
  const [collectionId, setCollectionId] = useState<string | null>(() => localStorage.getItem('docchat.collection'))
  const [documents, setDocuments] = useState<Doc[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [view, setView] = useState<View>({ kind: 'chat' })
  const [rightTab, setRightTab] = useState<'sources' | 'settings'>('sources')
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null)
  const [flashN, setFlashN] = useState<number | null>(null)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [toast, setToast] = useState<{ text: string; error: boolean } | null>(null)
  const [settings, updateSettings] = useSettings()
  const abort = useRef<AbortController | null>(null)

  const notify = useCallback((text: string, error = false) => {
    setToast({ text, error })
    setTimeout(() => setToast(null), error ? 6000 : 3000)
  }, [])
  const fail = useCallback((e: unknown) => notify((e as Error).message || String(e), true), [notify])

  // ---- loading
  const loadCollections = useCallback(async () => {
    const list = await api.collections()
    setCollections(list)
    setCollectionId((current) => (current && list.some((c) => c.id === current) ? current : (list[0]?.id ?? null)))
  }, [])
  const loadCollection = useCallback(async (id: string) => {
    const [docs, convs] = await Promise.all([api.documents(id), api.conversations(id)])
    setDocuments(docs)
    setConversations(convs)
    return convs
  }, [])

  useEffect(() => {
    api.health().then(setHealth).catch(() => notify('The API is not reachable. Start it with: docchat serve', true))
    api.models().then(setModels).catch(() => undefined)
    loadCollections().catch(fail)
  }, [])

  useEffect(() => {
    if (!collectionId) {
      setDocuments([])
      setConversations([])
      setConversationId(null)
      setMessages([])
      return
    }
    localStorage.setItem('docchat.collection', collectionId)
    setConversationId(null)
    setMessages([])
    setView({ kind: 'chat' })
    loadCollection(collectionId).then((convs) => { if (convs[0]) selectConversation(convs[0].id) }).catch(fail)
  }, [collectionId])

  async function selectConversation(id: string) {
    try {
      const conv = await api.conversation(id)
      setConversationId(id)
      setMessages(conv.messages)
      const last = [...conv.messages].reverse().find((m) => m.role === 'assistant')
      setSelectedMessageId(last?.id ?? null)
      setView({ kind: 'chat' })
    } catch (e) {
      fail(e)
    }
  }

  // ---- actions
  async function createCollection(name: string) {
    try {
      const c = await api.createCollection(name)
      await loadCollections()
      setCollectionId(c.id)
    } catch (e) {
      fail(e)
    }
  }
  async function deleteCollection(id: string) {
    const c = collections.find((x) => x.id === id)
    if (!confirm(`Delete collection "${c?.name}" with ${c?.document_count} documents and all its chats?`)) return
    try {
      await api.deleteCollection(id)
      await loadCollections()
    } catch (e) {
      fail(e)
    }
  }
  async function newConversation() {
    if (!collectionId) return
    try {
      const conv = await api.createConversation(collectionId)
      setConversations([{ ...conv, message_count: 0 }, ...conversations])
      setConversationId(conv.id)
      setMessages([])
      setSelectedMessageId(null)
      setView({ kind: 'chat' })
    } catch (e) {
      fail(e)
    }
  }
  async function deleteConversation(id: string) {
    try {
      await api.deleteConversation(id)
      setConversations(conversations.filter((c) => c.id !== id))
      if (conversationId === id) {
        setConversationId(null)
        setMessages([])
      }
    } catch (e) {
      fail(e)
    }
  }
  async function upload(file: File, fields: UploadFields): Promise<string> {
    if (!collectionId) throw new Error('select a collection first')
    const doc = await api.upload(collectionId, file, {
      strategy: fields.strategy, chunk_size: String(fields.chunk_size), overlap: String(fields.overlap),
      mask_pii: String(fields.mask_pii), ocr: String(fields.ocr), metadata: JSON.stringify(fields.metadata),
    })
    setDocuments((docs) => [...docs, doc])
    loadCollections().catch(() => undefined)
    const pii = Object.entries(doc.ingest.pii_counts).map(([k, v]) => `${v} ${k}`).join(', ')
    return `${doc.chunk_count} chunks in ${doc.ingest.seconds}s` + (pii ? ` · masked ${pii}` : '') + (doc.ingest.ocr_pages.length ? ` · OCR on ${doc.ingest.ocr_pages.length} page(s)` : '') + (doc.ingest.flagged_chunks ? ` · ${doc.ingest.flagged_chunks} chunk flagged for instructions` : '') + (doc.ingest.warnings.length ? ` · ${doc.ingest.warnings.join('; ')}` : '')
  }
  async function deleteDocument(id: string) {
    if (!confirm('Delete this document and its chunks?')) return
    try {
      await api.deleteDocument(id)
      setDocuments(documents.filter((d) => d.id !== id))
      setView({ kind: 'chat' })
      loadCollections().catch(() => undefined)
    } catch (e) {
      fail(e)
    }
  }

  async function sendQuestion(question: string) {
    let convId = conversationId
    if (!convId) {
      if (!collectionId) return
      const conv = await api.createConversation(collectionId).catch((e) => { fail(e); return null })
      if (!conv) return
      convId = conv.id
      setConversations([{ ...conv, message_count: 0 }, ...conversations])
      setConversationId(convId)
    }
    const tempUser: Message = { id: 'pending-user', conversation_id: convId, role: 'user', content: question, sources: [], trace: {} as Trace, settings: {}, feedback: null, created_at: new Date().toISOString() }
    const tempAssistant: Message = { ...tempUser, id: 'pending-assistant', role: 'assistant', content: '', streaming: true, stage: 'retrieving' }
    setMessages((m) => [...m, tempUser, tempAssistant])
    setBusy(true)
    setRightTab('sources')
    abort.current = new AbortController()
    let assistantId = 'pending-assistant'
    const patch = (update: (m: Message) => Message) => setMessages((ms) => ms.map((m) => (m.id === assistantId ? update(m) : m)))
    try {
      await ask(convId, question, settings, (event, data) => {
        if (event === 'start') {
          const ids = data as { user_message_id: string; assistant_message_id: string }
          setMessages((ms) => ms.map((m) => (m.id === 'pending-user' ? { ...m, id: ids.user_message_id } : m.id === 'pending-assistant' ? { ...m, id: ids.assistant_message_id } : m)))
          assistantId = ids.assistant_message_id
          setSelectedMessageId(assistantId)
        } else if (event === 'stage') patch((m) => ({ ...m, stage: data.name as string }))
        else if (event === 'sources') patch((m) => ({ ...m, sources: data.sources as Source[] }))
        else if (event === 'token') patch((m) => ({ ...m, content: m.content + (data.text as string) }))
        else if (event === 'done') {
          const saved = data.message as Message
          patch(() => ({ ...saved, streaming: false }))
        } else if (event === 'error') patch((m) => ({ ...m, streaming: false, error: String(data.message) }))
      }, abort.current.signal)
    } catch (e) {
      if ((e as Error).name === 'AbortError') patch((m) => ({ ...m, streaming: false, content: m.content || '(stopped)' }))
      else patch((m) => ({ ...m, streaming: false, error: (e as Error).message }))
    }
    setBusy(false)
    api.conversations(collectionId!).then(setConversations).catch(() => undefined)
  }

  async function feedback(id: string, value: number | null) {
    try {
      await api.feedback(id, value)
      setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, feedback: value } : m)))
    } catch (e) {
      fail(e)
    }
  }

  const conversation = conversations.find((c) => c.id === conversationId) ?? null
  const selectedMessage = messages.find((m) => m.id === selectedMessageId) ?? null
  const activeDoc = view.kind === 'document' ? documents.find((d) => d.id === view.id) ?? null : null

  return (
    <div className="app">
      <Sidebar
        health={health}
        collections={collections}
        collectionId={collectionId}
        onSelectCollection={setCollectionId}
        onCreateCollection={createCollection}
        onDeleteCollection={deleteCollection}
        documents={documents}
        activeDocumentId={activeDoc?.id ?? null}
        onOpenDocument={(id) => setView({ kind: 'document', id })}
        onUpload={() => setUploadOpen(true)}
        conversations={conversations}
        conversationId={conversationId}
        onSelectConversation={selectConversation}
        onNewConversation={newConversation}
        onDeleteConversation={deleteConversation}
        evalActive={view.kind === 'eval'}
        onShowEval={() => setView({ kind: 'eval' })}
      />
      <main className="main">
        <div className="topbar">
          <h2>
            {view.kind === 'chat' && (conversation ? conversation.title : 'Chat')}
            {view.kind === 'document' && (activeDoc?.title || 'Document')}
            {view.kind === 'eval' && 'Evaluation'}
          </h2>
          {view.kind === 'chat' && conversation && <span className="mono">{conversation.id}</span>}
          <div className="spacer" />
          {health && (
            <span className={`badge ${health.ollama_reachable ? 'ok' : 'warn'}`} title={health.llm_base_url}>
              {health.ollama_reachable ? 'Ollama online' : 'Ollama not reachable'}
            </span>
          )}
          {view.kind !== 'chat' && <button className="btn small" onClick={() => setView({ kind: 'chat' })}>Back to chat</button>}
        </div>
        {view.kind === 'chat' && (
          <ChatView
            conversation={conversation}
            messages={messages}
            busy={busy}
            settings={settings}
            documents={documents}
            selectedMessageId={selectedMessageId}
            onAsk={sendQuestion}
            onStop={() => abort.current?.abort()}
            onSelectMessage={(id, n) => { setSelectedMessageId(id); setRightTab('sources'); setFlashN(n ?? null); if (n) setTimeout(() => setFlashN(null), 1500) }}
            onFeedback={feedback}
            onSettings={updateSettings}
            onNewChat={newConversation}
          />
        )}
        {view.kind === 'document' && activeDoc && (
          <DocumentView doc={activeDoc} onBack={() => setView({ kind: 'chat' })} onSaved={(d) => { setDocuments(documents.map((x) => (x.id === d.id ? d : x))); notify('Metadata saved') }} onDelete={deleteDocument} onError={(m) => notify(m, true)} />
        )}
        {view.kind === 'eval' && collectionId && <EvalView collectionId={collectionId} settings={settings} onError={(m) => notify(m, true)} />}
      </main>
      <aside className="right">
        <div className="tabs">
          <button className={rightTab === 'sources' ? 'on' : ''} onClick={() => setRightTab('sources')}>Sources &amp; trace</button>
          <button className={rightTab === 'settings' ? 'on' : ''} onClick={() => setRightTab('settings')}>Model &amp; retrieval</button>
        </div>
        {rightTab === 'sources' ? <SourcesPanel message={selectedMessage} flashN={flashN} /> : <SettingsPanel settings={settings} onChange={updateSettings} models={models} health={health} />}
      </aside>
      {uploadOpen && <UploadDialog health={health} onClose={() => setUploadOpen(false)} onUpload={upload} />}
      {toast && <div className={`toast ${toast.error ? 'error' : ''}`}>{toast.text}</div>}
    </div>
  )
}
