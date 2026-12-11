import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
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
import { useConfirm } from './hooks/useConfirm'
import { useGarden } from './hooks/useGarden'
import { useLiveAnswers } from './hooks/useLiveAnswers'
import { useToast } from './hooks/useToast'
import type { Folder, Health, Message, ModelsInfo } from './types'

/**
 * Composes the screens. The data lives in hooks: useGarden (collections, documents, folders, chats, chips),
 * useLiveAnswers (answers streaming per chat), useSettings, useToast and useConfirm. What stays here is the
 * navigation state (page, open chat, open document, dialogs) and the handlers that tie a screen to the data.
 */
export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [models, setModels] = useState<ModelsInfo | null>(null)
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
  const flashTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [settings, updateSettings] = useSettings()
  const { toast, notify, fail } = useToast()
  const { confirm, dialog: confirmDialog } = useConfirm()
  const garden = useGarden(fail)
  const { collectionId, collections, documents, folders, facets, conversations, loadFacets } = garden
  const onAnswerFinished = useCallback(() => { if (collectionId) garden.refreshConversations(collectionId) }, [collectionId, garden.refreshConversations])
  const liveAnswers = useLiveAnswers({ currentConversationId: conversationId, setMessages, onStarted: setSelectedMessageId, onFinished: onAnswerFinished })
  const busy = liveAnswers.isLive(conversationId)
  // Replies to a chat selection that is no longer the latest are dropped, so switching chats quickly cannot show
  // one chat's messages under another chat's title.
  const selectSeq = useRef(0)

  useEffect(() => { document.documentElement.setAttribute('data-theme', settings.theme) }, [settings.theme])
  useEffect(() => {
    api.health().then(setHealth).catch(() => notify('The API is not reachable. Start it with: docchat serve', true))
    api.models().then(setModels).catch(() => undefined)
  }, [notify])
  // Switching garden closes whatever was open in the previous one.
  useEffect(() => {
    setConversationId(null)
    setMessages([])
    setActiveFolderId(null)
    setOpenDocId(null)
    setSetup(false)
  }, [collectionId])

  async function selectConversation(id: string) {
    const seq = ++selectSeq.current
    try {
      const conv = await api.conversation(id)
      if (seq !== selectSeq.current) return
      setConversationId(id)
      setSetup(false)
      garden.mergeConversation(conv)
      const shown = liveAnswers.overlay(id, conv.messages) // an answer still streaming for this chat sits on top of what is saved
      setMessages(shown)
      const last = [...shown].reverse().find((m) => m.role === 'assistant')
      setSelectedMessageId(last?.id ?? null)
    } catch (e) {
      fail(e)
    }
  }

  // ---- gardens (collections)
  async function deleteCollection(id: string) {
    const c = collections.find((x) => x.id === id)
    if (await confirm(`Delete garden "${c?.name}" with ${c?.document_count} documents and all its chats?`)) await garden.deleteCollection(id)
  }

  // ---- folders
  async function deleteFolder(folder: Folder) {
    if (!(await confirm(`Delete folder "${folder.name}"? Its documents and sub-folders move up one level.`))) return
    if (activeFolderId === folder.id) setActiveFolderId(folder.parent_id)
    await garden.deleteFolder(folder)
  }

  // ---- documents
  async function doUpload(file: File, fields: UploadFields): Promise<string> {
    const doc = await garden.uploadDocument(file, {
      strategy: fields.strategy, chunk_size: String(fields.chunk_size), overlap: String(fields.overlap), mask_pii: String(fields.mask_pii),
      ocr: String(fields.ocr), metadata: JSON.stringify(fields.metadata), folder_id: fields.folder_id ?? '',
    })
    const pii = Object.entries(doc.ingest.pii_counts).map(([k, v]) => `${v} ${k}`).join(', ')
    return `${doc.chunk_count} chunks in ${doc.ingest.seconds}s` + (pii ? ` · masked ${pii}` : '') + (doc.ingest.ocr_pages.length ? ` · OCR on ${doc.ingest.ocr_pages.length} page(s)` : '') + (doc.ingest.flagged_chunks ? ` · ${doc.ingest.flagged_chunks} chunk flagged for instructions` : '') + (doc.ingest.warnings.length ? ` · ${doc.ingest.warnings.join('; ')}` : '')
  }
  async function deleteDocument(id: string) {
    if (!(await confirm('Delete this document and its chunks?'))) return
    if (await garden.deleteDocument(id)) setOpenDocId(null)
  }

  // ---- chats
  // A new chat starts on the knowledge-selection step; the chat itself opens once that is confirmed.
  async function newConversation() {
    const scope = activeFolderId && page === 'knowledge' ? { folder_ids: [activeFolderId] } : {}
    const conv = await garden.createConversation(scope)
    if (!conv) return
    setConversationId(conv.id)
    setMessages([])
    setSelectedMessageId(null)
    setSourcesOpen(false)
    setPage('agents')
    setSetup(true)
  }
  async function startChat(title: string, folder_ids: string[], document_ids: string[]) {
    if (conversationId) await garden.patchConversation(conversationId, { title, folder_ids, document_ids })
    setSetup(false)
  }
  async function deleteConversation(id: string) {
    const c = conversations.find((x) => x.id === id)
    if (!(await confirm(`Delete the chat "${c?.title ?? id}" and its messages?`))) return
    liveAnswers.stop(id)
    if ((await garden.deleteConversation(id)) && conversationId === id) { setConversationId(null); setMessages([]) }
  }

  function sendQuestion(question: string) {
    if (conversationId && collectionId) liveAnswers.send(conversationId, question, settings)
  }

  async function feedback(id: string, value: number | null) {
    try { await api.feedback(id, value); setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, feedback: value } : m))) } catch (e) { fail(e) }
  }

  function openCitation(message: Message, n: number) {
    setSelectedMessageId(message.id)
    setSourcesOpen(true)
    setFlashN(n)
    if (flashTimer.current) clearTimeout(flashTimer.current)
    flashTimer.current = setTimeout(() => setFlashN(null), 1500)
    const source = message.sources.find((s) => s.n === n)
    const doc = source && documents.find((d) => d.id === source.document_id)
    if (source && doc) setViewer({ doc, chunkId: source.chunk_id, sentence: sentenceFor(message.content, n), page: source.page })
  }

  const current = collections.find((c) => c.id === collectionId) ?? null
  const conversation = conversations.find((c) => c.id === conversationId) ?? null
  // The composer's filter chips follow the open chat's knowledge: a chat on one document is not offered the whole garden.
  // The scope is compared by value, so a refreshed conversation list with the same scope does not refetch.
  const scopeKey = conversation ? JSON.stringify({ folder_ids: conversation.folder_ids, document_ids: conversation.document_ids }) : ''
  useEffect(() => {
    if (collectionId && page === 'agents') loadFacets(collectionId, scopeKey ? (JSON.parse(scopeKey) as { folder_ids: string[]; document_ids: string[] }) : undefined)
  }, [collectionId, scopeKey, page, loadFacets])
  useEffect(() => () => { if (flashTimer.current) clearTimeout(flashTimer.current) }, [])
  const selectedMessage = messages.find((m) => m.id === selectedMessageId) ?? null
  const openDoc = openDocId ? documents.find((d) => d.id === openDocId) ?? null : null
  const scopeLabel = !conversation ? 'no chat' : (conversation.folder_ids?.length || conversation.document_ids?.length)
    ? `${conversation.folder_ids?.length ?? 0} folder${conversation.folder_ids?.length === 1 ? '' : 's'}, ${conversation.document_ids?.length ?? 0} doc${conversation.document_ids?.length === 1 ? '' : 's'}`
    : 'whole garden'

  const chatPanel = (
    <ChatPanel
      conversation={conversation} messages={messages} busy={busy} settings={settings} facets={facets} health={health} models={models}
      selectedMessageId={selectedMessageId} scopeLabel={scopeLabel}
      onAsk={sendQuestion} onStop={() => conversationId && liveAnswers.stop(conversationId)}
      onSelectMessage={(id) => { setSelectedMessageId(id); setSourcesOpen(true) }}
      onCite={openCitation} onFeedback={feedback} onSettings={updateSettings} onNewChat={newConversation} onRename={(title) => conversationId && garden.patchConversation(conversationId, { title })}
      onKnowledge={() => setSetup(true)} sourcesOpen={sourcesOpen} onToggleSources={() => setSourcesOpen((v) => !v)}
    />
  )

  return (
    <div className="app">
      <TopBar
        page={page} onPage={(pg) => { setPage(pg); if (pg === 'knowledge') setOpenDocId(null) }}
        health={health} collections={collections} collectionId={collectionId}
        onSelectCollection={garden.setCollectionId} onCreateCollection={garden.createCollection} onDeleteCollection={deleteCollection}
        theme={settings.theme} onTheme={(theme) => updateSettings((s) => ({ ...s, theme }))}
        onOpenSettings={() => setSettingsOpen(true)}
      />
      <main className="main">
        {page === 'home' && (
          <Home gardenName={current?.name ?? null} documents={documents.length} folders={folders.length} chats={conversations.length}
            onKnowledge={() => { setOpenDocId(null); setPage('knowledge') }} onAgents={() => setPage('agents')} />
        )}
        {page === 'knowledge' && !openDoc && current && (
          <section className="workspace">
            <KnowledgeHub
              gardenName={current.name} folders={folders} documents={documents} activeFolderId={activeFolderId}
              onSelectFolder={setActiveFolderId} onOpenDocument={setOpenDocId}
              onUploadFiles={(files) => setUpload({ files, folderId: activeFolderId })} onUploadClick={() => setUpload({ files: [], folderId: activeFolderId })}
              onNewFolder={(parentId) => setFolderDialog({ folder: null, parentId })} onEditFolder={(folder) => setFolderDialog({ folder, parentId: folder.parent_id })}
              onDeleteFolder={deleteFolder}
            />
          </section>
        )}
        {page === 'knowledge' && !current && <div className="empty"><h3>Create a knowledge garden</h3><div>Use the ＋ next to "Garden" at the top. A garden is one index; folders organise it.</div></div>}
        {page === 'knowledge' && openDoc && (
          <section className="workspace">
            <DocumentView
              doc={openDoc} folders={folders} onBack={() => setOpenDocId(null)}
              onSaved={(d) => { garden.replaceDocument(d); notify('Metadata saved') }}
              onDelete={deleteDocument} onView={setViewer} onMove={garden.moveDocument} onError={(m) => notify(m, true)} onFacetsChanged={() => collectionId && loadFacets(collectionId)}
            />
          </section>
        )}
        {page === 'agents' && (
          <div className={`agents ${sourcesOpen && conversation && !setup ? 'with-side' : ''}`}>
            <AgentRail conversations={conversations} conversationId={conversationId} liveIds={liveAnswers.liveIds} onSelect={selectConversation} onNew={newConversation} onDelete={deleteConversation} />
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
      {folderDialog && <FolderDialog folders={folders} folder={folderDialog.folder} parentId={folderDialog.parentId} onClose={() => setFolderDialog(null)} onSave={(name, parentId, metadata) => garden.saveFolder(folderDialog.folder, name, parentId, metadata)} />}
      {viewer && <DocViewer target={viewer} onClose={() => setViewer(null)} />}
      {settingsOpen && (
        <div className="overlay" onClick={() => setSettingsOpen(false)}>
          <div className="dialog" style={{ width: 'min(640px, 94vw)' }} onClick={(e) => e.stopPropagation()}>
            <div className="row" style={{ marginBottom: 6 }}><h2 className="grow" style={{ margin: 0 }}>Model &amp; retrieval</h2><button className="icon-btn" onClick={() => setSettingsOpen(false)}>✕</button></div>
            <SettingsPanel settings={settings} onChange={updateSettings} models={models} health={health} />
          </div>
        </div>
      )}
      {confirmDialog}
      {toast && <div className={`toast ${toast.error ? 'error' : ''}`}>{toast.text}</div>}
    </div>
  )
}
