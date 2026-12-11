import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ask } from './api'
import { useSettings } from './settings'
import { AgentRail } from './components/AgentRail'
import { AgentSetup } from './components/AgentSetup'
import { ChatPanel } from './components/ChatPanel'
import { DocumentView } from './components/DocumentView'
import { DocViewer, type ViewerTarget } from './components/DocViewer'
import { EvalView } from './components/EvalView'
import { FolderDialog } from './components/FolderDialog'
import { Home } from './components/Home'
import { KnowledgeHub } from './components/KnowledgeHub'
import { SettingsPanel } from './components/SettingsPanel'
import { SourcesPanel } from './components/SourcesPanel'
import { TopBar, type Page } from './components/TopBar'
import { UploadDialog, type UploadFields } from './components/UploadDialog'
import { sentenceFor } from './highlight'
import type { Collection, Conversation, Doc, DocumentMeta, Facets, Folder, Health, Message, ModelsInfo, Source, Stage, Trace } from './types'

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [models, setModels] = useState<ModelsInfo | null>(null)
  const [collections, setCollections] = useState<Collection[]>([])
  const [collectionId, setCollectionId] = useState<string | null>(() => localStorage.getItem('docchat.collection'))
  const [documents, setDocuments] = useState<Doc[]>([])
  const [folders, setFolders] = useState<Folder[]>([])
  const [facets, setFacets] = useState<Facets | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [page, setPage] = useState<Page>('home')
  const [setup, setSetup] = useState(false)        // the knowledge-selection step of a chat is showing
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [activeFolderId, setActiveFolderId] = useState<string | null>(null)
  const [openDocId, setOpenDocId] = useState<string | null>(null)
  const [viewer, setViewer] = useState<ViewerTarget | null>(null)
  const [folderDialog, setFolderDialog] = useState<{ folder: Folder | null; parentId: string | null } | null>(null)
  const [upload, setUpload] = useState<{ files: File[]; folderId: string | null } | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null)
  const [flashN, setFlashN] = useState<number | null>(null)
  const [toast, setToast] = useState<{ text: string; error: boolean } | null>(null)
  const [settings, updateSettings] = useSettings()
  // Answers in flight, by chat. An answer keeps streaming after the user opens another chat: every event lands in
  // its entry here and is mirrored to the screen only while its chat is the open one.
  interface Live { user: Message; assistant: Message; abort: AbortController }
  const live = useRef(new Map<string, Live>())
  const [liveIds, setLiveIds] = useState<string[]>([])
  const currentConv = useRef<string | null>(null)
  useEffect(() => { currentConv.current = conversationId }, [conversationId])
  const busy = conversationId !== null && liveIds.includes(conversationId)

  const notify = useCallback((text: string, error = false) => {
    setToast({ text, error })
    setTimeout(() => setToast(null), error ? 6000 : 3000)
  }, [])
  const fail = useCallback((e: unknown) => notify((e as Error).message || String(e), true), [notify])

  useEffect(() => { document.documentElement.setAttribute('data-theme', settings.theme) }, [settings.theme])

  // ---- loading
  const loadCollections = useCallback(async () => {
    const list = await api.collections()
    setCollections(list)
    setCollectionId((current) => (current && list.some((c) => c.id === current) ? current : (list[0]?.id ?? null)))
  }, [])
  const loadFacets = useCallback((id: string, scope?: { folder_ids?: string[]; document_ids?: string[] }) => api.facets(id, scope).then(setFacets).catch(() => setFacets(null)), [])
  const loadCollection = useCallback(async (id: string) => {
    const [docs, fs, convs] = await Promise.all([api.documents(id), api.folders(id), api.conversations(id)])
    setDocuments(docs)
    setFolders(fs)
    setConversations(convs)
    loadFacets(id)
    return convs
  }, [loadFacets])

  useEffect(() => {
    api.health().then(setHealth).catch(() => notify('The API is not reachable. Start it with: docchat serve', true))
    api.models().then(setModels).catch(() => undefined)
    loadCollections().catch(fail)
  }, [])

  useEffect(() => {
    if (!collectionId) {
      setDocuments([]); setFolders([]); setConversations([]); setConversationId(null); setMessages([]); setFacets(null)
      return
    }
    localStorage.setItem('docchat.collection', collectionId)
    setConversationId(null)
    setMessages([])
    setActiveFolderId(null)
    setOpenDocId(null)
    setSetup(false)
    loadCollection(collectionId).catch(fail)
  }, [collectionId])

  async function selectConversation(id: string) {
    try {
      const conv = await api.conversation(id)
      setConversationId(id)
      setSetup(false)
      setConversations((cs) => cs.map((c) => (c.id === id ? { ...c, ...conv, messages: undefined } : c)))
      // an answer still streaming for this chat is shown on top of what the server has saved so far
      const entry = live.current.get(id)
      const shown = entry ? [...conv.messages.filter((m) => m.id !== entry.user.id && m.id !== entry.assistant.id), entry.user, entry.assistant] : conv.messages
      setMessages(shown)
      const last = [...shown].reverse().find((m) => m.role === 'assistant')
      setSelectedMessageId(last?.id ?? null)
    } catch (e) {
      fail(e)
    }
  }

  // ---- gardens (collections)
  async function createCollection(name: string) {
    try { const c = await api.createCollection(name); await loadCollections(); setCollectionId(c.id) } catch (e) { fail(e) }
  }
  async function deleteCollection(id: string) {
    const c = collections.find((x) => x.id === id)
    if (!confirm(`Delete garden "${c?.name}" with ${c?.document_count} documents and all its chats?`)) return
    try { await api.deleteCollection(id); await loadCollections() } catch (e) { fail(e) }
  }

  // ---- folders
  async function saveFolder(name: string, parentId: string | null, metadata: DocumentMeta) {
    if (!collectionId) return
    try {
      if (folderDialog?.folder) await api.updateFolder(folderDialog.folder.id, { name, metadata, parent_id: parentId })
      else await api.createFolder(collectionId, name, parentId, metadata)
      setFolders(await api.folders(collectionId))
      loadFacets(collectionId)
    } catch (e) { fail(e); throw e }
  }
  async function deleteFolder(folder: Folder) {
    if (!collectionId || !confirm(`Delete folder "${folder.name}"? Its documents and sub-folders move up one level.`)) return
    try {
      await api.deleteFolder(folder.id)
      if (activeFolderId === folder.id) setActiveFolderId(folder.parent_id)
      await loadCollection(collectionId)
    } catch (e) { fail(e) }
  }
  async function moveDocument(doc: Doc, folderId: string | null) {
    try {
      const updated = await api.moveDocument(doc.id, folderId)
      setDocuments((ds) => ds.map((d) => (d.id === doc.id ? updated : d)))
      if (collectionId) { setFolders(await api.folders(collectionId)); loadFacets(collectionId) }
    } catch (e) { fail(e) }
  }

  // ---- documents
  async function doUpload(file: File, fields: UploadFields): Promise<string> {
    if (!collectionId) throw new Error('create a garden first')
    const doc = await api.upload(collectionId, file, {
      strategy: fields.strategy, chunk_size: String(fields.chunk_size), overlap: String(fields.overlap), mask_pii: String(fields.mask_pii),
      ocr: String(fields.ocr), metadata: JSON.stringify(fields.metadata), folder_id: fields.folder_id ?? '',
    })
    setDocuments((docs) => [...docs, doc])
    api.folders(collectionId).then(setFolders).catch(() => undefined)
    loadCollections().catch(() => undefined)
    loadFacets(collectionId)
    const pii = Object.entries(doc.ingest.pii_counts).map(([k, v]) => `${v} ${k}`).join(', ')
    return `${doc.chunk_count} chunks in ${doc.ingest.seconds}s` + (pii ? ` · masked ${pii}` : '') + (doc.ingest.ocr_pages.length ? ` · OCR on ${doc.ingest.ocr_pages.length} page(s)` : '') + (doc.ingest.flagged_chunks ? ` · ${doc.ingest.flagged_chunks} chunk flagged for instructions` : '') + (doc.ingest.warnings.length ? ` · ${doc.ingest.warnings.join('; ')}` : '')
  }
  async function deleteDocument(id: string) {
    if (!confirm('Delete this document and its chunks?')) return
    try {
      await api.deleteDocument(id)
      setDocuments(documents.filter((d) => d.id !== id))
      setOpenDocId(null)
      loadCollections().catch(() => undefined)
      if (collectionId) { api.folders(collectionId).then(setFolders).catch(() => undefined); loadFacets(collectionId) }
    } catch (e) { fail(e) }
  }

  // ---- chats
  // A new chat starts on the knowledge-selection step; the chat itself opens once that is confirmed.
  async function newConversation() {
    if (!collectionId) return
    try {
      const scope = activeFolderId && page === 'knowledge' ? { folder_ids: [activeFolderId] } : {}
      const conv = await api.createConversation(collectionId, scope)
      setConversations([{ ...conv, message_count: 0 }, ...conversations])
      setConversationId(conv.id)
      setMessages([])
      setSelectedMessageId(null)
      setSourcesOpen(false)
      setPage('agents')
      setSetup(true)
    } catch (e) { fail(e) }
  }
  async function startChat(title: string, folder_ids: string[], document_ids: string[]) {
    await patchConversation({ title, folder_ids, document_ids })
    setSetup(false)
  }
  async function deleteConversation(id: string) {
    try {
      live.current.get(id)?.abort.abort()
      await api.deleteConversation(id)
      setConversations(conversations.filter((c) => c.id !== id))
      if (conversationId === id) { setConversationId(null); setMessages([]) }
    } catch (e) { fail(e) }
  }
  async function patchConversation(patch: { title?: string; document_ids?: string[]; folder_ids?: string[] }) {
    if (!conversationId) return
    try {
      const updated = await api.updateConversation(conversationId, patch)
      setConversations((cs) => cs.map((c) => (c.id === conversationId ? { ...c, ...updated } : c)))
    } catch (e) { fail(e) }
  }

  async function sendQuestion(question: string) {
    const convId = conversationId
    if (!convId || !collectionId || live.current.has(convId)) return
    const user: Message = { id: `pending-user-${convId}`, conversation_id: convId, role: 'user', content: question, sources: [], trace: {} as Trace, settings: {}, feedback: null, created_at: new Date().toISOString() }
    const assistant: Message = { ...user, id: `pending-assistant-${convId}`, role: 'assistant', content: '', streaming: true, stages: [] }
    const entry: Live = { user, assistant, abort: new AbortController() }
    live.current.set(convId, entry)
    setLiveIds((ids) => [...ids, convId])
    setMessages((m) => [...m, user, assistant])
    const show = (prevId: string, next: Message) => { if (currentConv.current === convId) setMessages((ms) => ms.map((m) => (m.id === prevId ? next : m))) }
    const patch = (update: (m: Message) => Message) => { const prev = entry.assistant; entry.assistant = update(prev); show(prev.id, entry.assistant) }
    try {
      await ask(convId, question, settings, (event, data) => {
        if (event === 'start') {
          const ids = data as { user_message_id: string; assistant_message_id: string }
          const prevUser = entry.user
          entry.user = { ...prevUser, id: ids.user_message_id }
          show(prevUser.id, entry.user)
          patch((m) => ({ ...m, id: ids.assistant_message_id }))
          if (currentConv.current === convId) setSelectedMessageId(ids.assistant_message_id)
        } else if (event === 'stage') patch((m) => ({ ...m, stages: [...(m.stages ?? []), data as unknown as Stage] }))
        else if (event === 'sources') patch((m) => ({ ...m, sources: data.sources as Source[] }))
        else if (event === 'token') patch((m) => ({ ...m, content: m.content + (data.text as string) }))
        else if (event === 'done') patch(() => ({ ...(data.message as Message), streaming: false }))
        else if (event === 'error') patch((m) => ({ ...m, streaming: false, error: String(data.message) }))
      }, entry.abort.signal)
    } catch (e) {
      if ((e as Error).name === 'AbortError') patch((m) => ({ ...m, streaming: false, content: m.content || '(stopped)' }))
      else patch((m) => ({ ...m, streaming: false, error: (e as Error).message }))
    }
    live.current.delete(convId)
    setLiveIds((ids) => ids.filter((i) => i !== convId))
    api.conversations(collectionId).then((cs) => setConversations(cs)).catch(() => undefined)
  }

  async function feedback(id: string, value: number | null) {
    try { await api.feedback(id, value); setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, feedback: value } : m))) } catch (e) { fail(e) }
  }

  function openCitation(message: Message, n: number) {
    setSelectedMessageId(message.id)
    setSourcesOpen(true)
    setFlashN(n)
    setTimeout(() => setFlashN(null), 1500)
    const source = message.sources.find((s) => s.n === n)
    const doc = source && documents.find((d) => d.id === source.document_id)
    if (source && doc) setViewer({ doc, chunkId: source.chunk_id, sentence: sentenceFor(message.content, n), page: source.page })
  }

  const garden = collections.find((c) => c.id === collectionId) ?? null
  const conversation = conversations.find((c) => c.id === conversationId) ?? null
  // The composer's filter chips follow the open chat's knowledge: a chat on one document is not offered the whole garden.
  const scopeKey = JSON.stringify([conversation?.folder_ids ?? [], conversation?.document_ids ?? []])
  useEffect(() => {
    if (collectionId && page === 'agents') loadFacets(collectionId, conversation ? { folder_ids: conversation.folder_ids, document_ids: conversation.document_ids } : undefined)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [collectionId, conversationId, scopeKey, page, loadFacets])
  const selectedMessage = messages.find((m) => m.id === selectedMessageId) ?? null
  const openDoc = openDocId ? documents.find((d) => d.id === openDocId) ?? null : null
  const scopeLabel = !conversation ? 'no chat' : (conversation.folder_ids?.length || conversation.document_ids?.length)
    ? `${conversation.folder_ids?.length ?? 0} folder${conversation.folder_ids?.length === 1 ? '' : 's'}, ${conversation.document_ids?.length ?? 0} doc${conversation.document_ids?.length === 1 ? '' : 's'}`
    : 'whole garden'

  const chatPanel = (
    <ChatPanel
      conversation={conversation} messages={messages} busy={busy} settings={settings} facets={facets} health={health} models={models}
      selectedMessageId={selectedMessageId} scopeLabel={scopeLabel}
      onAsk={sendQuestion} onStop={() => conversationId && live.current.get(conversationId)?.abort.abort()}
      onSelectMessage={(id) => { setSelectedMessageId(id); setSourcesOpen(true) }}
      onCite={openCitation} onFeedback={feedback} onSettings={updateSettings} onNewChat={newConversation} onRename={(title) => patchConversation({ title })}
      onKnowledge={() => setSetup(true)} sourcesOpen={sourcesOpen} onToggleSources={() => setSourcesOpen((v) => !v)}
    />
  )

  return (
    <div className="app">
      <TopBar
        page={page} onPage={(pg) => { setPage(pg); if (pg === 'knowledge') setOpenDocId(null) }}
        health={health} collections={collections} collectionId={collectionId}
        onSelectCollection={setCollectionId} onCreateCollection={createCollection} onDeleteCollection={deleteCollection}
        theme={settings.theme} onTheme={(theme) => updateSettings((s) => ({ ...s, theme }))}
        onOpenSettings={() => setSettingsOpen(true)}
      />
      <main className="main">
        {page === 'home' && (
          <Home gardenName={garden?.name ?? null} documents={documents.length} folders={folders.length} chats={conversations.length}
            onKnowledge={() => { setOpenDocId(null); setPage('knowledge') }} onAgents={() => setPage('agents')} />
        )}
        {page === 'knowledge' && !openDoc && garden && (
          <section className="workspace">
            <KnowledgeHub
              gardenName={garden.name} folders={folders} documents={documents} activeFolderId={activeFolderId}
              onSelectFolder={setActiveFolderId} onOpenDocument={setOpenDocId}
              onUploadFiles={(files) => setUpload({ files, folderId: activeFolderId })} onUploadClick={() => setUpload({ files: [], folderId: activeFolderId })}
              onNewFolder={(parentId) => setFolderDialog({ folder: null, parentId })} onEditFolder={(folder) => setFolderDialog({ folder, parentId: folder.parent_id })}
              onDeleteFolder={deleteFolder}
            />
          </section>
        )}
        {page === 'knowledge' && !garden && <div className="empty"><h3>Create a knowledge garden</h3><div>Use the ＋ next to "Garden" at the top. A garden is one index; folders organise it.</div></div>}
        {page === 'knowledge' && openDoc && (
          <section className="workspace">
            <DocumentView
              doc={openDoc} folders={folders} onBack={() => setOpenDocId(null)}
              onSaved={(d) => { setDocuments(documents.map((x) => (x.id === d.id ? d : x))); notify('Metadata saved') }}
              onDelete={deleteDocument} onView={setViewer} onMove={moveDocument} onError={(m) => notify(m, true)} onFacetsChanged={() => collectionId && loadFacets(collectionId)}
            />
          </section>
        )}
        {page === 'agents' && (
          <div className={`agents ${sourcesOpen && conversation && !setup ? 'with-side' : ''}`}>
            <AgentRail conversations={conversations} conversationId={conversationId} liveIds={liveIds} onSelect={selectConversation} onNew={newConversation} onDelete={deleteConversation} />
            {conversation && setup ? (
              <AgentSetup key={conversation.id} conversation={conversation} folders={folders} documents={documents} onStart={startChat}
                onCancel={messages.length ? () => setSetup(false) : null} />
            ) : chatPanel}
            {sourcesOpen && conversation && !setup && (
              <aside className="side">
                <div className="row" style={{ padding: '12px 14px 0' }}><b className="grow">Sources &amp; trace</b><button className="icon-btn" onClick={() => setSourcesOpen(false)}>✕</button></div>
                <SourcesPanel message={selectedMessage} flashN={flashN} documents={documents} onView={setViewer} />
              </aside>
            )}
          </div>
        )}
        {page === 'eval' && collectionId && <section className="workspace"><EvalView collectionId={collectionId} settings={settings} onError={(m) => notify(m, true)} /></section>}
      </main>
      {upload && <UploadDialog health={health} folders={folders} initialFolderId={upload.folderId} initialFiles={upload.files} onClose={() => setUpload(null)} onUpload={doUpload} />}
      {folderDialog && <FolderDialog folders={folders} folder={folderDialog.folder} parentId={folderDialog.parentId} onClose={() => setFolderDialog(null)} onSave={saveFolder} />}
      {viewer && <DocViewer target={viewer} onClose={() => setViewer(null)} />}
      {settingsOpen && (
        <div className="overlay" onClick={() => setSettingsOpen(false)}>
          <div className="dialog" style={{ width: 'min(640px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ marginBottom: 6 }}><h2 className="grow" style={{ margin: 0 }}>Model &amp; retrieval</h2><button className="icon-btn" onClick={() => setSettingsOpen(false)}>✕</button></div>
            <SettingsPanel settings={settings} onChange={updateSettings} models={models} health={health} />
          </div>
        </div>
      )}
      {toast && <div className={`toast ${toast.error ? 'error' : ''}`}>{toast.text}</div>}
    </div>
  )
}
