import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { Collection, Conversation, Doc, DocumentMeta, Facets, Folder } from '../types'

export type Scope = { folder_ids?: string[]; document_ids?: string[] }

/**
 * Everything the app knows about the selected garden (collection): its documents, folders, chats and filter chips,
 * with the loading and the mutations that keep them current. App.tsx composes the screens; this hook owns the data.
 */
export function useGarden(onError: (e: unknown) => void) {
  const [collections, setCollections] = useState<Collection[]>([])
  const [collectionId, setCollectionId] = useState<string | null>(() => localStorage.getItem('docchat.collection'))
  const [documents, setDocuments] = useState<Doc[]>([])
  const [folders, setFolders] = useState<Folder[]>([])
  const [facets, setFacets] = useState<Facets | null>(null)
  const [conversations, setConversations] = useState<Conversation[]>([])

  const loadCollections = useCallback(async () => {
    const list = await api.collections()
    setCollections(list)
    setCollectionId((current) => (current && list.some((c) => c.id === current) ? current : (list[0]?.id ?? null)))
  }, [])
  const loadFacets = useCallback((id: string, scope?: Scope) => api.facets(id, scope).then(setFacets).catch(() => setFacets(null)), [])
  const refreshFolders = useCallback((id: string) => api.folders(id).then(setFolders).catch(() => undefined), [])
  const refreshConversations = useCallback((id: string) => api.conversations(id).then(setConversations).catch(() => undefined), [])
  const loadCollection = useCallback(async (id: string) => {
    const [docs, fs, convs] = await Promise.all([api.documents(id), api.folders(id), api.conversations(id)])
    setDocuments(docs)
    setFolders(fs)
    setConversations(convs)
    loadFacets(id)
  }, [loadFacets])

  useEffect(() => { loadCollections().catch(onError) }, [loadCollections, onError])
  useEffect(() => {
    if (!collectionId) {
      setDocuments([]); setFolders([]); setConversations([]); setFacets(null)
      return
    }
    localStorage.setItem('docchat.collection', collectionId)
    loadCollection(collectionId).catch(onError)
  }, [collectionId, loadCollection, onError])

  // ---- gardens
  async function createCollection(name: string) {
    try { const c = await api.createCollection(name); await loadCollections(); setCollectionId(c.id) } catch (e) { onError(e) }
  }
  async function deleteCollection(id: string) {
    try { await api.deleteCollection(id); await loadCollections() } catch (e) { onError(e) }
  }

  // ---- folders
  async function saveFolder(existing: Folder | null, name: string, parentId: string | null, metadata: DocumentMeta) {
    if (!collectionId) return
    try {
      if (existing) await api.updateFolder(existing.id, { name, metadata, parent_id: parentId })
      else await api.createFolder(collectionId, name, parentId, metadata)
      setFolders(await api.folders(collectionId))
      loadFacets(collectionId)
    } catch (e) { onError(e); throw e }
  }
  async function deleteFolder(folder: Folder) {
    if (!collectionId) return
    try { await api.deleteFolder(folder.id); await loadCollection(collectionId) } catch (e) { onError(e) }
  }

  // ---- documents
  async function moveDocument(doc: Doc, folderId: string | null) {
    try {
      const updated = await api.moveDocument(doc.id, folderId)
      setDocuments((ds) => ds.map((d) => (d.id === doc.id ? updated : d)))
      if (collectionId) { refreshFolders(collectionId); loadFacets(collectionId) }
    } catch (e) { onError(e) }
  }
  async function uploadDocument(file: File, fields: Record<string, string>) {
    if (!collectionId) throw new Error('create a garden first')
    const doc = await api.upload(collectionId, file, fields)
    setDocuments((docs) => [...docs, doc])
    refreshFolders(collectionId)
    loadCollections().catch(() => undefined)
    loadFacets(collectionId)
    return doc
  }
  async function deleteDocument(id: string) {
    try {
      await api.deleteDocument(id)
      setDocuments((docs) => docs.filter((d) => d.id !== id))
      loadCollections().catch(() => undefined)
      if (collectionId) { refreshFolders(collectionId); loadFacets(collectionId) }
      return true
    } catch (e) { onError(e); return false }
  }
  function replaceDocument(doc: Doc) {
    setDocuments((docs) => docs.map((d) => (d.id === doc.id ? doc : d)))
  }

  // ---- chats
  async function createConversation(scope: Scope) {
    if (!collectionId) return null
    try {
      const conv = await api.createConversation(collectionId, scope)
      setConversations((cs) => [{ ...conv, message_count: 0 }, ...cs])
      return conv
    } catch (e) { onError(e); return null }
  }
  async function patchConversation(id: string, patch: { title?: string; document_ids?: string[]; folder_ids?: string[] }) {
    try {
      const updated = await api.updateConversation(id, patch)
      setConversations((cs) => cs.map((c) => (c.id === id ? { ...c, ...updated } : c)))
    } catch (e) { onError(e) }
  }
  function mergeConversation(conv: Conversation) {
    setConversations((cs) => cs.map((c) => (c.id === conv.id ? { ...c, ...conv, messages: undefined } : c)))
  }
  async function deleteConversation(id: string) {
    try { await api.deleteConversation(id); setConversations((cs) => cs.filter((c) => c.id !== id)); return true } catch (e) { onError(e); return false }
  }

  return {
    collections, collectionId, setCollectionId, documents, folders, facets, conversations,
    loadFacets, refreshConversations,
    createCollection, deleteCollection, saveFolder, deleteFolder,
    moveDocument, uploadDocument, deleteDocument, replaceDocument,
    createConversation, patchConversation, mergeConversation, deleteConversation,
  }
}
