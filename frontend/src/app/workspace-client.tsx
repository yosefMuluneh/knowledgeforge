"use client";

import Link from "next/link";
import { useContext } from "react";
import { AuthContext } from "./auth-gate";
import type { ReactNode } from "react";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

type Workspace = { id: string; name: string; created_at: string };

const LAST_WORKSPACE_STORAGE_KEY = "knowledgeforge:last-workspace-id";
type DocumentItem = {
  id: string;
  workspace_id: string;
  filename: string;
  status: "pending" | "processing" | "completed" | "failed";
  created_at: string;
  error_message?: string | null;
};
type Conversation = { id: string; workspace_id: string; title: string | null; created_at: string };
type Citation = {
  source_id: string;
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number: number;
};
type Message = {
  id: string;
  conversation_id: string;
  sequence_number: number;
  role: "user" | "assistant";
  content: string;
  abstained: boolean | null;
  citations: Citation[] | null;
  created_at: string;
};
type Chunk = { id: string; document_id: string; page_number: number; chunk_index: number; content: string };

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/backend${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      message = typeof data.detail === "string" ? data.detail : message;
    } catch {
      // Keep the HTTP status message when the upstream response is not JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function shortDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(value));
}

function statusLabel(status: DocumentItem["status"]) {
  return status === "completed" ? "Ready" : status === "processing" ? "Processing" : status === "pending" ? "Queued" : "Failed";
}


function normalizeMarkdown(value: string) {
  return value
    .replace(/\\([*_#-])/g, "$1")
    .replace(/&#x20;|&#32;|&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&");
}

function MarkdownInline({ text, citations, onCitationClick }: {
  text: string;
  citations: Citation[];
  onCitationClick: (citation: Citation) => void;
}) {
  const tokens = normalizeMarkdown(text).split(/(\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*|_[^_\n]+_|\[S\d+\])/g);
  return <>{tokens.map((token, index) => {
    const citationMatch = token.match(/^\[(S\d+)\]$/);
    if (citationMatch) {
      const citation = citations.find((item) => item.source_id === citationMatch[1]);
      return citation
        ? <button className="inline-citation" key={index} onClick={() => onCitationClick(citation)} title={"Open " + citation.filename + ", page " + citation.page_number}>{citationMatch[1]}</button>
        : <span className="inline-citation-text" key={index}>{citationMatch[1]}</span>;
    }
    if ((token.startsWith("**") && token.endsWith("**")) || (token.startsWith("__") && token.endsWith("__"))) {
      return <strong key={index}><MarkdownInline text={token.slice(2, -2)} citations={citations} onCitationClick={onCitationClick} /></strong>;
    }
    if ((token.startsWith("*") && token.endsWith("*")) || (token.startsWith("_") && token.endsWith("_"))) {
      return <em key={index}>{token.slice(1, -1)}</em>;
    }
    return token;
  })}</>;
}

function MarkdownContent({ content, citations, onCitationClick }: {
  content: string;
  citations: Citation[];
  onCitationClick: (citation: Citation) => void;
}) {
  const lines = normalizeMarkdown(content).replace(/\r\n?/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let paragraph: string[] = [];
  let listItems: Array<{ text: string; indent: number; ordered: boolean }> = [];

  const flushParagraph = () => {
    if (!paragraph.length) return;
    blocks.push(<p key={blocks.length}>{paragraph.map((line) => line.trim()).join(" ")}</p>);
    paragraph = [];
  };
  const flushList = () => {
    if (!listItems.length) return;
    const ListTag = listItems[0].ordered ? "ol" : "ul";
    blocks.push(
      <ListTag className="answer-list" key={blocks.length}>
        {listItems.map((item, index) => (
          <li className={item.indent > 0 ? "answer-list-nested" : undefined} key={index}>
            <MarkdownInline text={item.text} citations={citations} onCitationClick={onCitationClick} />
          </li>
        ))}
      </ListTag>,
    );
    listItems = [];
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    if (!line.trim()) { flushParagraph(); flushList(); continue; }
    const heading = line.match(/^\s{0,3}(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph(); flushList();
      const level = heading[1].length;
      const text = <MarkdownInline text={heading[2]} citations={citations} onCitationClick={onCitationClick} />;
      blocks.push(level === 1 ? <h3 key={blocks.length}>{text}</h3> : level === 2 ? <h4 key={blocks.length}>{text}</h4> : <h5 key={blocks.length}>{text}</h5>);
      continue;
    }
    const list = line.match(/^(\s*)(?:[-*+]\s+|\d+[.)]\s+)(.+)$/);
    if (list) {
      flushParagraph();
      listItems.push({ text: list[2], indent: list[1].length, ordered: /^\s*\d/.test(line) });
      continue;
    }
    if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
      flushParagraph(); flushList(); blocks.push(<hr key={blocks.length} />); continue;
    }
    flushList();
    paragraph.push(line);
  }
  flushParagraph(); flushList();

  return <div className="markdown-content">{blocks}</div>;
}

export default function WorkspaceClient() {
  const { profile, signOut } = useContext(AuthContext);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [view, setView] = useState<"ask" | "library">("ask");
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [editingConversationId, setEditingConversationId] = useState("");
  const [conversationTitleDraft, setConversationTitleDraft] = useState("");
  const [conversationToDelete, setConversationToDelete] = useState<Conversation | null>(null);
  const [deletingConversationId, setDeletingConversationId] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [question, setQuestion] = useState("");
  const [source, setSource] = useState<{ citation: Citation; chunk: Chunk | null } | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshingWorkspace, setRefreshingWorkspace] = useState(false);
  const [workspaceModalOpen, setWorkspaceModalOpen] = useState(false);
  const [creatingWorkspace, setCreatingWorkspace] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [trackedUploadId, setTrackedUploadId] = useState("");
  const [sending, setSending] = useState(false);
  const [pendingQuestion, setPendingQuestion] = useState<{ query: string; status: "searching" | "failed"; error?: string } | null>(null);
  const [busySource, setBusySource] = useState("");
  const [selectedDocumentId, setSelectedDocumentId] = useState("");
  const [deletingDocumentId, setDeletingDocumentId] = useState("");
  const [documentToDelete, setDocumentToDelete] = useState<DocumentItem | null>(null);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const pullStartY = useRef<number | null>(null);
  const [scrollbarActive, setScrollbarActive] = useState(false);
  const scrollbarTimer = useRef<number | null>(null);
  const handleScrollableAreaScroll = () => {
    setScrollbarActive(true);
    if (scrollbarTimer.current !== null) window.clearTimeout(scrollbarTimer.current);
    scrollbarTimer.current = window.setTimeout(() => setScrollbarActive(false), 850);
  };

  useEffect(() => () => {
    if (scrollbarTimer.current !== null) window.clearTimeout(scrollbarTimer.current);
  }, []);

  const workspace = useMemo(
    () => workspaces.find((item) => item.id === workspaceId) ?? null,
    [workspaces, workspaceId],
  );
  const selectedDocument = useMemo(
    () => documents.find((item) => item.id === selectedDocumentId && item.status === "completed") ?? null,
    [documents, selectedDocumentId],
  );
  const readyCount = documents.filter((item) => item.status === "completed").length;
  const activeCount = documents.filter((item) => item.status === "pending" || item.status === "processing").length;
  const trackedUpload = documents.find((item) => item.id === trackedUploadId) ?? null;
  useEffect(() => {
    if (trackedUpload?.status !== "completed") return;
    const timer = window.setTimeout(() => setTrackedUploadId((current) => current === trackedUpload.id ? "" : current), 5000);
    return () => window.clearTimeout(timer);
  }, [trackedUpload?.id, trackedUpload?.status]);

  const workspaceLoadRequest = useRef(0);

  const loadWorkspaceData = useCallback(async (id: string) => {
    const requestId = ++workspaceLoadRequest.current;
    if (!id) {
      setDocuments([]);
      setConversations([]);
      setConversationId("");
      setMessages([]);
      setSelectedDocumentId("");
      return;
    }

    try {
      const [docs, chats] = await Promise.all([
        api<DocumentItem[]>(`/workspaces/${id}/documents`),
        api<Conversation[]>(`/workspaces/${id}/conversations`),
      ]);
      if (requestId !== workspaceLoadRequest.current) return;

      setDocuments(docs);
      setSelectedDocumentId((current) =>
        current && docs.some((item) => item.id === current && item.status === "completed")
          ? current
          : "",
      );
      setConversations(chats);
      setConversationId((current) => current && chats.some((item) => item.id === current) ? current : chats[0]?.id ?? "");
    } catch (err) {
      if (requestId === workspaceLoadRequest.current) {
        setError(err instanceof Error ? err.message : "Could not load workspace");
      }
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const items = await api<Workspace[]>("/workspaces");
        if (cancelled) return;
        setWorkspaces(items);
        let savedWorkspaceId = "";
        try {
          savedWorkspaceId = window.localStorage.getItem(LAST_WORKSPACE_STORAGE_KEY) ?? "";
        } catch {
          // Continue with the default workspace when browser storage is unavailable.
        }
        const initialWorkspaceId = items.some((item) => item.id === savedWorkspaceId)
          ? savedWorkspaceId
          : items[0]?.id ?? "";
        setWorkspaceId(initialWorkspaceId);
        await loadWorkspaceData(initialWorkspaceId);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load workspaces");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
      workspaceLoadRequest.current += 1;
    };
  }, [loadWorkspaceData]);

  useEffect(() => {
    if (!workspaceId) return;
    try {
      window.localStorage.setItem(LAST_WORKSPACE_STORAGE_KEY, workspaceId);
    } catch {
      // Workspace selection still works when browser storage is unavailable.
    }
  }, [workspaceId]);

  async function refreshWorkspace() {
    if (!workspaceId || refreshingWorkspace) return;
    setRefreshingWorkspace(true);
    setError("");
    try {
      await loadWorkspaceData(workspaceId);
      if (conversationId) {
        await loadMessages(workspaceId, conversationId);
      }
    } finally {
      setRefreshingWorkspace(false);
    }
  }

  useEffect(() => {
    // Document status is the only workspace data that changes in the background.
    // Conversations are refreshed after explicit user actions, not polled.
    if (!workspaceId || activeCount === 0) return;
    let cancelled = false;
    let inFlight = false;
    async function refreshDocuments() {
      if (inFlight) return;
      inFlight = true;
      try {
        const docs = await api<DocumentItem[]>(`/workspaces/${workspaceId}/documents`);
        if (cancelled) return;
        setDocuments(docs);
        setSelectedDocumentId((current) =>
          current && docs.some((item) => item.id === current && item.status === "completed")
            ? current
            : "",
        );
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not refresh documents");
      } finally {
        inFlight = false;
      }
    }
    const timer = window.setInterval(() => { void refreshDocuments(); }, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [workspaceId, activeCount]);

  const loadMessages = useCallback(async (id: string, chatId: string) => {
    if (!id || !chatId) { setMessages([]); return; }
    try {
      setMessages(await api<Message[]>(`/workspaces/${id}/conversations/${chatId}/messages`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load conversation");
    }
  }, []);

  useEffect(() => {
    if (!workspaceId || !conversationId) return;
    let cancelled = false;
    async function load() {
      try {
        const items = await api<Message[]>(`/workspaces/${workspaceId}/conversations/${conversationId}/messages`);
        if (!cancelled) setMessages(items);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load conversation");
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [workspaceId, conversationId]);

  async function createWorkspace(event: FormEvent): Promise<boolean> {
    event.preventDefault();
    const name = workspaceName.trim();
    if (!name) return false;
    setCreatingWorkspace(true);
    setError("");
    try {
      const created = await api<Workspace>("/workspaces", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      setWorkspaces((items) => [...items, created]);
      setWorkspaceId(created.id);
      await loadWorkspaceData(created.id);
      setWorkspaceName("");
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create workspace");
      return false;
    } finally {
      setCreatingWorkspace(false);
    }
  }

  async function createConversation() {
    if (!workspaceId) return;
    setError("");
    try {
      const created = await api<Conversation>(`/workspaces/${workspaceId}/conversations`, { method: "POST" });
      setConversations((items) => [...items, created]);
      setConversationId(created.id);
      setView("ask");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start a conversation");
    }
  }

  async function renameConversation(event: FormEvent, conversationIdToRename: string) {
    event.preventDefault();
    const title = conversationTitleDraft.trim();
    if (!workspaceId || !title) return;
    setError("");
    try {
      const updated = await api<Conversation>(
        `/workspaces/${workspaceId}/conversations/${conversationIdToRename}`,
        { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title }) },
      );
      setConversations((items) => items.map((item) => item.id === updated.id ? updated : item));
      setEditingConversationId("");
      setConversationTitleDraft("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rename conversation");
    }
  }

  async function deleteConversation() {
    const target = conversationToDelete;
    if (!workspaceId || !target || deletingConversationId) return;
    setDeletingConversationId(target.id);
    setError("");
    try {
      await api<void>(`/workspaces/${workspaceId}/conversations/${target.id}`, { method: "DELETE" });
      const remaining = conversations.filter((item) => item.id !== target.id);
      setConversations(remaining);
      if (conversationId === target.id) {
        const next = remaining[remaining.length - 1];
        setConversationId(next?.id ?? "");
        setMessages([]);
        setPendingQuestion(null);
        setSource(null);
      }
      setConversationToDelete(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete conversation");
    } finally {
      setDeletingConversationId("");
    }
  }

  async function uploadDocument(file?: File) {
    if (!file || !workspaceId) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Choose a PDF file.");
      return;
    }
    setUploading(true);
    setError("");
    try {
      const uploaded = await api<DocumentItem>(
        `/workspaces/${workspaceId}/documents?filename=${encodeURIComponent(file.name)}`,
        { method: "POST", headers: { "Content-Type": "application/pdf" }, body: file },
      );
      setDocuments((items) => [...items.filter((item) => item.id !== uploaded.id), uploaded]);
      setTrackedUploadId(uploaded.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function deleteDocument() {
    const document = documentToDelete;
    if (!workspaceId || !document || deletingDocumentId) return;

    setDeletingDocumentId(document.id);
    setError("");
    try {
      await api<void>(`/workspaces/${workspaceId}/documents/${document.id}`, {
        method: "DELETE",
      });
      setDocuments((items) => items.filter((item) => item.id !== document.id));
      setSelectedDocumentId((current) => current === document.id ? "" : current);
      setDocumentToDelete(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete document");
    } finally {
      setDeletingDocumentId("");
    }
  }

  async function submitQuestion(query: string, retry = false) {
    if (!query || !workspaceId || sending) return;
    setSending(true);
    setError("");
    setPendingQuestion({ query, status: "searching" });
    if (!retry) setQuestion("");
    try {
      let activeConversationId = conversationId;
      if (!activeConversationId) {
        const created = await api<Conversation>(`/workspaces/${workspaceId}/conversations`, { method: "POST" });
        activeConversationId = created.id;
        setConversations((items) => [...items, created]);
        setConversationId(created.id);
      }
      await api(`/workspaces/${workspaceId}/conversations/${activeConversationId}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query,
          limit: 5,
          mode: "hybrid",
          rerank: false,
          document_id: selectedDocumentId || null,
        }),
      });
      setPendingQuestion(null);
      await loadMessages(workspaceId, activeConversationId);
      await loadWorkspaceData(workspaceId);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Answer generation failed";
      setPendingQuestion({ query, status: "failed", error: message });
    } finally {
      setSending(false);
      composer.current?.focus();
    }
  }

  async function sendQuestion(event: FormEvent) {
    event.preventDefault();
    await submitQuestion(question.trim());
  }

  async function openSource(citation: Citation) {
    setBusySource(citation.chunk_id);
    setSource({ citation, chunk: null });
    try {
      const chunks = await api<Chunk[]>(
        `/workspaces/${workspaceId}/documents/${citation.document_id}/chunks`,
      );
      const chunk = chunks.find((item) => item.id === citation.chunk_id) ?? null;
      setSource({ citation, chunk });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load source passage");
    } finally {
      setBusySource("");
    }
  }

  if (loading) {
    return <main className="loading-screen"><div className="brand-mark">K</div><span>Opening your workspace…</span></main>;
  }

  return (
    <div className="app-shell">
      {mobileDrawerOpen && <button className="mobile-drawer-backdrop" type="button" aria-label="Close navigation" onClick={() => setMobileDrawerOpen(false)} />}
      <aside className={mobileDrawerOpen ? "sidebar mobile-drawer-open" : "sidebar"}>
        <Link className="brand" href="/" aria-label="KnowledgeForge home">
          <span className="brand-mark">K</span>
          <span>Knowledge<span className="brand-light">Forge</span><small>DOCUMENT INTELLIGENCE</small></span>
        </Link>

        <div className="workspace-switcher">
          <label htmlFor="workspace-select">WORKSPACE</label>
          <details className="workspace-menu">
            <summary aria-label="Choose workspace" aria-haspopup="listbox">
              <span>{workspace?.name ?? "No workspaces yet"}</span>
              <span className="workspace-menu-chevron" aria-hidden="true">⌄</span>
            </summary>
            {workspaces.length > 0 && (
              <div className="workspace-menu-options" role="listbox" aria-label="Workspaces">
                {workspaces.map((item) => (
                  <button
                    type="button"
                    role="option"
                    aria-selected={workspaceId === item.id}
                    className={workspaceId === item.id ? "workspace-menu-option selected" : "workspace-menu-option"}
                    key={item.id}
                    onClick={(event) => {
                      event.currentTarget.closest("details")?.removeAttribute("open");
                      if (item.id === workspaceId) return;
                      setWorkspaceId(item.id);
                      setSelectedDocumentId("");
                      setPendingQuestion(null);
                      setSource(null);
                      void loadWorkspaceData(item.id);
                    }}
                  >
                    <span>{item.name}</span>
                    {workspaceId === item.id && <span aria-hidden="true">✓</span>}
                  </button>
                ))}
              </div>
            )}
          </details>
        </div>

        <button className="drawer-new-workspace" type="button" onClick={() => { setWorkspaceName(""); setWorkspaceModalOpen(true); setMobileDrawerOpen(false); }}>＋ New workspace</button>
        <div className="side-section-label">YOUR SPACE</div>
        <nav className="side-nav" aria-label="Workspace navigation">
          <button className={view === "ask" ? "nav-item active" : "nav-item"} onClick={() => { setView("ask"); setMobileDrawerOpen(false); }}>
            <span className="nav-icon">✳</span> Ask your documents
          </button>
          <button className={view === "library" ? "nav-item active" : "nav-item"} onClick={() => { setView("library"); setMobileDrawerOpen(false); }}>
            <span className="nav-icon">▤</span> Document library
            <span className="nav-count">{documents.length}</span>
          </button>
        </nav>

        <div className="side-divider" />
        <div className="conversation-heading">
          <span className="side-section-label">RECENT CONVERSATIONS</span>
          <button className="icon-button small" onClick={() => void createConversation()} disabled={!workspaceId} aria-label="New conversation">＋</button>
        </div>
        <div className="conversation-list">
          {conversations.length === 0
            ? <p className="sidebar-empty">Your conversations will appear here.</p>
            : conversations.slice().reverse().map((chat) => (
              <div className={conversationId === chat.id ? "conversation-row selected" : "conversation-row"} key={chat.id}>
                {editingConversationId === chat.id ? (
                  <form className="conversation-rename-form" onSubmit={(event) => void renameConversation(event, chat.id)}>
                    <input autoFocus aria-label="Conversation title" value={conversationTitleDraft} maxLength={120} onChange={(event) => setConversationTitleDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Escape") setEditingConversationId(""); }} />
                    <button type="submit" aria-label="Save conversation title" disabled={!conversationTitleDraft.trim()}>✓</button>
                    <button type="button" aria-label="Cancel renaming" onClick={() => setEditingConversationId("")}>×</button>
                  </form>
                ) : (
                  <>
                    <button className="conversation-item" onClick={() => { setConversationId(chat.id); setPendingQuestion(null); setView("ask"); setMobileDrawerOpen(false); }}>
                      <span className="conversation-dot" />
                      <span>{chat.title || `New chat · ${shortDate(chat.created_at)}`}</span>
                    </button>
                    <div className="conversation-actions">
                      <button type="button" aria-label={`Rename ${chat.title || "conversation"}`} title="Rename chat" onClick={() => { setEditingConversationId(chat.id); setConversationTitleDraft(chat.title || ""); }}>✎</button>
                      <button type="button" className="conversation-delete" aria-label={`Delete ${chat.title || "conversation"}`} title="Delete chat" onClick={() => { setMobileDrawerOpen(false); setConversationToDelete(chat); }}>
                        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3m3 0-.8 13H6.8L6 7m4 3v7m4-7v7" /></svg>
                      </button>
                    </div>
                  </>
                )}
              </div>
            ))}
        </div>

        <div className="sidebar-account">
          <div className="sidebar-account-avatar" aria-hidden="true">
            {profile?.picture_url
              ? <img src={profile.picture_url} alt="" />
              : <span>{profile?.name?.trim().charAt(0).toUpperCase() || "U"}</span>}
          </div>
          <div className="sidebar-account-details">
            <strong title={profile?.name || "Account"}>{profile?.name || "Account"}</strong>
            <span title={profile?.email || ""}>{profile?.email || ""}</span>
          </div>
          <button type="button" className="sidebar-signout" onClick={() => void signOut()} aria-label="Sign out" title="Sign out">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 17l5-5-5-5m5 5H3m9-9h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" /></svg>
          </button>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><b>/</b><strong>{workspace?.name ?? "Getting started"}</strong></div>
          <button className="button button-quiet header-icon-button mobile-hamburger" type="button" onClick={() => setMobileDrawerOpen(true)} aria-label="Open navigation" title="Open navigation">☰</button>
          <div className="mobile-workspace-picker">
            <details className="workspace-menu">
              <summary aria-label="Choose workspace" aria-haspopup="listbox">
                <span>{workspace?.name ?? "No workspace"}</span>
                <span className="workspace-menu-chevron" aria-hidden="true">⌄</span>
              </summary>
              {workspaces.length > 0 && (
                <div className="workspace-menu-options" role="listbox" aria-label="Workspaces">
                  {workspaces.map((item) => (
                    <button
                      type="button"
                      role="option"
                      aria-selected={workspaceId === item.id}
                      className={workspaceId === item.id ? "workspace-menu-option selected" : "workspace-menu-option"}
                      key={item.id}
                      onClick={(event) => {
                        event.currentTarget.closest("details")?.removeAttribute("open");
                        if (item.id === workspaceId) return;
                        setWorkspaceId(item.id);
                        setSelectedDocumentId("");
                        setPendingQuestion(null);
                        setSource(null);
                        void loadWorkspaceData(item.id);
                      }}
                    >
                      <span>{item.name}</span>
                      {workspaceId === item.id && <span aria-hidden="true">✓</span>}
                    </button>
                  ))}
                </div>
              )}
            </details>
          </div>
          {view === "ask" && workspace && (
            <div className="mobile-source-picker">
              <details className="source-menu">
                <summary aria-label="Choose document source" aria-haspopup="listbox" aria-disabled={readyCount === 0 || sending}>
                  <span>{selectedDocument?.filename ?? "All documents"}</span>
                  <span className="workspace-menu-chevron" aria-hidden="true">⌄</span>
                </summary>
                {readyCount > 0 && (
                  <div className="workspace-menu-options" role="listbox" aria-label="Document sources">
                    <button type="button" role="option" aria-selected={!selectedDocumentId} className={!selectedDocumentId ? "workspace-menu-option selected" : "workspace-menu-option"} onClick={(event) => { event.currentTarget.closest("details")?.removeAttribute("open"); setSelectedDocumentId(""); }} disabled={sending}>
                      <span>All ready documents</span>{!selectedDocumentId && <span aria-hidden="true">✓</span>}
                    </button>
                    {documents.filter((item) => item.status === "completed").map((item) => (
                      <button type="button" role="option" aria-selected={selectedDocumentId === item.id} className={selectedDocumentId === item.id ? "workspace-menu-option selected" : "workspace-menu-option"} key={item.id} onClick={(event) => { event.currentTarget.closest("details")?.removeAttribute("open"); setSelectedDocumentId(item.id); }} disabled={sending}>
                        <span>{item.filename}</span>{selectedDocumentId === item.id && <span aria-hidden="true">✓</span>}
                      </button>
                    ))}
                  </div>
                )}
              </details>
            </div>
          )}
          <div className="topbar-actions">
            {workspace && <span className="connection-pill"><span /> API connected</span>}
            {workspace && (
              <button className="button button-quiet header-icon-button desktop-refresh" onClick={() => void refreshWorkspace()} disabled={refreshingWorkspace} aria-label="Refresh workspace" title="Refresh workspace">
                {refreshingWorkspace ? "…" : "↻"}<span className="header-action-label">Refresh</span>
              </button>
            )}
            <button className="button button-quiet header-icon-button desktop-new-workspace" onClick={() => { setWorkspaceName(""); setWorkspaceModalOpen(true); }} aria-label="New workspace" title="New workspace"><span aria-hidden="true">＋</span><span className="header-action-label">New workspace</span></button>
            
            {view === "library" && <button className="button button-quiet header-icon-button mobile-ask" onClick={() => setView("ask")} aria-label="Back to chat" title="Back to chat">←</button>}
          </div>
        </header>

        <input ref={fileInput} className="visually-hidden" type="file" accept="application/pdf,.pdf" onChange={(event) => void uploadDocument(event.target.files?.[0])} />
        {error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}

        {!workspace ? (
          <section className="welcome-screen">
            <div className="welcome-orbit">✳</div>
            <p className="eyebrow">YOUR PRIVATE KNOWLEDGE SPACE</p>
            <h1>Make your documents<br /><em>work for you.</em></h1>
            <p className="welcome-copy">Create a workspace, add your PDFs, and ask questions with answers grounded in the original pages.</p>
            <form className="create-workspace-card" onSubmit={createWorkspace}>
              <label htmlFor="first-workspace">Name your first workspace</label>
              <div className="inline-form">
                <input id="first-workspace" value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} placeholder="e.g. Research library" maxLength={200} />
                <button className="button button-primary" disabled={creatingWorkspace || !workspaceName.trim()}>{creatingWorkspace ? "Creating…" : "Create workspace"}</button>
              </div>
            </form>
          </section>
        ) : view === "library" ? (
          <section
            className={scrollbarActive ? "content-view scrollbar-active" : "content-view"}
            onScroll={handleScrollableAreaScroll}
            onTouchStart={(event) => { pullStartY.current = event.touches[0]?.clientY ?? null; }}
            onTouchEnd={(event) => {
              const startY = pullStartY.current;
              pullStartY.current = null;
              const endY = event.changedTouches[0]?.clientY;
              if (startY !== null && endY !== undefined && endY - startY > 75 && event.currentTarget.scrollTop <= 0) void refreshWorkspace();
            }}
          >
            <div className="page-heading">
              <div><p className="eyebrow">YOUR KNOWLEDGE BASE</p><h1>Document library</h1><p>Manage the source material behind your answers.</p></div>
              <button className="button button-primary" onClick={() => fileInput.current?.click()} disabled={uploading}>＋ {uploading ? "Uploading…" : "Upload PDF"}</button>
            </div>
            <div className="stats-row">
              <div className="stat-card"><span>ALL DOCUMENTS</span><strong>{documents.length}</strong></div>
              <div className="stat-card"><span>READY TO SEARCH</span><strong>{readyCount}</strong></div>
              <div className="stat-card"><span>PROCESSING</span><strong>{activeCount}</strong></div>
            </div>
            <button
              className="upload-dropzone"
              onClick={() => fileInput.current?.click()}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                void uploadDocument(event.dataTransfer.files[0]);
              }}
              disabled={uploading}
            >
              <span className="upload-symbol">↑</span><strong>{uploading ? "Uploading your PDF…" : "Drop a PDF into your knowledge base"}</strong>
              <span>or click to browse · PDF files up to 10 MB</span>
            </button>
            <div className="section-title"><h2>All documents</h2><span>{documents.length} {documents.length === 1 ? "file" : "files"}</span></div>
            {documents.length === 0 ? (
              <div className="empty-card"><span className="empty-icon">▤</span><strong>No documents yet</strong><p>Upload your first PDF to start building a searchable knowledge base.</p></div>
            ) : (
              <div className="document-list">
                {documents.map((doc) => (
                  <article className="document-row" key={doc.id}>
                    <a
                      className={doc.status === "completed" ? "pdf-icon document-file-link" : "pdf-icon"}
                      href={doc.status === "completed" ? `/api/backend/workspaces/${workspaceId}/documents/${doc.id}/file` : undefined}
                      target={doc.status === "completed" ? "_blank" : undefined}
                      rel={doc.status === "completed" ? "noopener noreferrer" : undefined}
                      aria-label={doc.status === "completed" ? `Open ${doc.filename}` : `PDF ${statusLabel(doc.status)}`}
                      aria-disabled={doc.status !== "completed"}
                      onClick={(event) => { if (doc.status !== "completed") event.preventDefault(); }}
                      title={doc.status === "completed" ? "Open PDF in a new tab" : "Available after processing finishes"}
                    >PDF</a>
                    <div className="document-details">
                      {doc.status === "completed" ? (
                        <a className="document-filename-link" href={`/api/backend/workspaces/${workspaceId}/documents/${doc.id}/file`} target="_blank" rel="noopener noreferrer">
                          <strong>{doc.filename}</strong><span className="document-external-arrow" aria-hidden="true">↗</span>
                        </a>
                      ) : <strong>{doc.filename}</strong>}
                      <span>Added {shortDate(doc.created_at)}</span>
                      {doc.status === "failed" && doc.error_message && <small>{doc.error_message}</small>}
                    </div>
                    <span className={`status-badge status-${doc.status}`}><i />{statusLabel(doc.status)}</span>
                    <button
                      className="document-delete"
                      type="button"
                      onClick={() => setDocumentToDelete(doc)}
                      disabled={Boolean(deletingDocumentId) || doc.status === "processing" || doc.status === "pending"}
                      title={doc.status === "processing" || doc.status === "pending" ? "Wait until processing finishes" : "Delete document"}
                      aria-label={`Delete ${doc.filename}`}
                    >
                      {deletingDocumentId === doc.id ? "Deleting…" : "Remove"}
                    </button>
                  </article>
                ))}
              </div>
            )}
          </section>
        ) : (
          <section className="chat-view">
            <div className="chat-heading">
              <div className="chat-heading-copy"><p className="eyebrow">EVIDENCE-GROUNDED AI</p><h1>Ask your knowledge.</h1><p>Answers are generated from your uploaded documents, with page-level sources.</p></div>
              <div className="chat-heading-tools">
                <span className="desktop-source-count">{readyCount} ready {readyCount === 1 ? "source document" : "source documents"}</span>
                <details className="source-menu desktop-heading-source-menu">
                  <summary aria-label="Choose which document to ask" aria-haspopup="listbox" aria-disabled={readyCount === 0 || sending}>
                    <span>{selectedDocument?.filename ?? "All ready documents"}</span>
                    <span className="workspace-menu-chevron" aria-hidden="true">⌄</span>
                  </summary>
                  {readyCount > 0 && (
                    <div className="workspace-menu-options" role="listbox" aria-label="Document sources">
                      <button type="button" role="option" aria-selected={!selectedDocumentId} className={!selectedDocumentId ? "workspace-menu-option selected" : "workspace-menu-option"} onClick={(event) => { event.currentTarget.closest("details")?.removeAttribute("open"); setSelectedDocumentId(""); }} disabled={sending}>
                        <span>All ready documents</span>{!selectedDocumentId && <span aria-hidden="true">✓</span>}
                      </button>
                      {documents.filter((item) => item.status === "completed").map((item) => (
                        <button type="button" role="option" aria-selected={selectedDocumentId === item.id} className={selectedDocumentId === item.id ? "workspace-menu-option selected" : "workspace-menu-option"} key={item.id} onClick={(event) => { event.currentTarget.closest("details")?.removeAttribute("open"); setSelectedDocumentId(item.id); }} disabled={sending}>
                          <span>{item.filename}</span>{selectedDocumentId === item.id && <span aria-hidden="true">✓</span>}
                        </button>
                      ))}
                    </div>
                  )}
                </details>
                <button className="button button-quiet heading-new-chat" onClick={() => void createConversation()} disabled={!workspace} aria-label="New chat" title="New chat">＋ <span>New chat</span></button>
              </div>
            </div>
            <div
              className={scrollbarActive ? "messages-area scrollbar-active" : "messages-area"}
              onScroll={handleScrollableAreaScroll}
              onTouchStart={(event) => { pullStartY.current = event.touches[0]?.clientY ?? null; }}
              onTouchEnd={(event) => {
                const startY = pullStartY.current;
                pullStartY.current = null;
                const endY = event.changedTouches[0]?.clientY;
                if (startY !== null && endY !== undefined && endY - startY > 75 && event.currentTarget.scrollTop <= 0) void refreshWorkspace();
              }}
            >
              {messages.length === 0 && !pendingQuestion ? (
                <div className="chat-empty">
                  <div className="empty-orbit">✳</div>
                  <h2>Start with a question.</h2>
                  <p>Ask something about the documents in <strong>{workspace.name}</strong>. Your answer will include sources you can open.</p>
                  <div className="suggestion-list">
                    {["Summarize the key ideas in my documents", "What are the main findings?", "Compare the important concepts across sources"].map((suggestion) => (
                      <button key={suggestion} onClick={() => setQuestion(suggestion)}>{suggestion}<span>↗</span></button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="message-list">
                  {messages.map((message) => (
                    <article className={message.role === "user" ? "message user-message" : "message assistant-message"} key={message.id}>
                      <div className="message-avatar">{message.role === "user" ? "Y" : "K"}</div>
                      <div className="message-body">
                        <div className="message-meta"><strong>{message.role === "user" ? "You" : "KnowledgeForge"}</strong><span>{shortDate(message.created_at)}</span>{message.abstained && <span className="abstain-label">INSUFFICIENT EVIDENCE</span>}</div>
                        {message.role === "assistant" ? <MarkdownContent content={message.content} citations={message.citations ?? []} onCitationClick={(citation) => void openSource(citation)} /> : <p className="user-message-text">{message.content}</p>}
                        {message.citations && message.citations.length > 0 && (
                          <div className="citation-list">
                            <span className="citation-label">SOURCES</span>
                            {message.citations.map((citation) => (
                              <button key={citation.source_id + citation.chunk_id} className="citation-chip" onClick={() => void openSource(citation)} disabled={busySource === citation.chunk_id}>
                                <span>{citation.source_id}</span>{citation.filename}<small>p. {citation.page_number}</small>
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    </article>
                  ))}
                  {pendingQuestion && (
                    <article className="message user-message optimistic-question">
                      <div className="message-avatar">Y</div>
                      <div className="message-body">
                        <div className="message-meta"><strong>You</strong><span>Just now</span></div>
                        <p className="user-message-text">{pendingQuestion.query}</p>
                      </div>
                    </article>
                  )}
                  {pendingQuestion?.status === "searching" && (
                    <article className="message assistant-message pending-answer">
                      <div className="message-avatar">K</div>
                      <div className="message-body">
                        <div className="message-meta"><strong>KnowledgeForge</strong><span>Working</span></div>
                        <div className="thinking-row"><span className="thinking-dots"><i /><i /><i /></span>Searching your documents and preparing an answer…</div>
                      </div>
                    </article>
                  )}
                  {pendingQuestion?.status === "failed" && (
                    <article className="message assistant-message failed-answer">
                      <div className="message-avatar">K</div>
                      <div className="message-body">
                        <div className="message-meta"><strong>KnowledgeForge</strong><span>Couldn’t complete</span></div>
                        <p>{pendingQuestion.error}</p>
                        <button className="retry-answer" onClick={() => void submitQuestion(pendingQuestion.query, true)} disabled={sending}>↻ Retry answer</button>
                      </div>
                    </article>
                  )}
                </div>
              )}
            </div>
            {trackedUpload && (
              <div className={trackedUpload.status === "failed" ? "upload-progress upload-progress-failed" : "upload-progress"} role="status">
                <span className="upload-progress-indicator" aria-hidden="true">{trackedUpload.status === "completed" ? "✓" : trackedUpload.status === "failed" ? "!" : ""}</span>
                <span><strong>{trackedUpload.status === "completed" ? "Document ready" : trackedUpload.status === "failed" ? "Processing failed" : "Preparing your document"}</strong><small>{trackedUpload.filename}{trackedUpload.status === "failed" && trackedUpload.error_message ? ` · ${trackedUpload.error_message}` : trackedUpload.status !== "completed" ? " · This may take a moment" : " · Ready to search"}</small></span>
                <button type="button" className="upload-progress-dismiss" onClick={() => setTrackedUploadId("")} aria-label="Dismiss upload status" title="Dismiss">×</button>
              </div>
            )}
            <form className="composer" onSubmit={sendQuestion}>
              <button className="composer-upload-button" type="button" onClick={() => fileInput.current?.click()} disabled={uploading || !workspaceId} aria-label={uploading ? "Uploading PDF" : "Upload PDF"} title={uploading ? "Uploading PDF…" : "Upload PDF"}>
                {uploading ? <span className="upload-spinner" aria-hidden="true" /> : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>}
              </button>
              <textarea ref={composer} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder={uploading ? "Uploading your PDF…" : "Ask a question about your documents…"} rows={2} maxLength={2000} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} />
              <button className="button button-primary send-button" disabled={!question.trim() || sending || readyCount === 0} aria-label={sending ? "Sending question" : "Send question"} title={sending ? "Sending…" : "Send question"}>
                {sending ? <span className="send-spinner" aria-hidden="true" /> : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6" /></svg>}
              </button>
            </form>
            {readyCount === 0 && <p className="composer-hint">Upload a PDF and wait for processing to finish before asking questions.</p>}
          </section>
        )}
      </main>

      {workspaceModalOpen && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !creatingWorkspace) setWorkspaceModalOpen(false); }}>
          <form className="modal-card" onSubmit={async (event) => { if (await createWorkspace(event)) setWorkspaceModalOpen(false); }}>
            <button type="button" className="modal-close" onClick={() => setWorkspaceModalOpen(false)} aria-label="Close">×</button>
            <p className="eyebrow">NEW KNOWLEDGE SPACE</p><h2>Create a workspace</h2><p>Keep documents and conversations organized by project.</p>
            <label htmlFor="workspace-name">Workspace name</label>
            <input id="workspace-name" autoFocus value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} placeholder="e.g. Product research" maxLength={200} />
            <button className="button button-primary modal-submit" disabled={creatingWorkspace || !workspaceName.trim()}>{creatingWorkspace ? "Creating…" : "Create workspace"}</button>
          </form>
        </div>
      )}

      {conversationToDelete && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget && !deletingConversationId) setConversationToDelete(null);
        }}>
          <section className="modal-card confirm-card" role="alertdialog" aria-modal="true" aria-labelledby="delete-conversation-title" aria-describedby="delete-conversation-description">
            <div className="confirm-icon" aria-hidden="true">!</div>
            <p className="eyebrow">DELETE CONVERSATION</p>
            <h2 id="delete-conversation-title">Delete this chat?</h2>
            <p id="delete-conversation-description"><strong>{conversationToDelete.title || `New chat · ${shortDate(conversationToDelete.created_at)}`}</strong> and all its messages will be permanently deleted. This action cannot be undone.</p>
            <div className="confirm-actions">
              <button type="button" className="button button-quiet" onClick={() => setConversationToDelete(null)} disabled={Boolean(deletingConversationId)}>Cancel</button>
              <button type="button" className="button button-danger" onClick={() => void deleteConversation()} disabled={Boolean(deletingConversationId)}>
                {deletingConversationId === conversationToDelete.id ? "Deleting…" : "Delete chat"}
              </button>
            </div>
          </section>
        </div>
      )}

      {documentToDelete && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !deletingDocumentId) setDocumentToDelete(null);
          }}
        >
          <section className="modal-card confirm-card" role="alertdialog" aria-modal="true" aria-labelledby="delete-document-title" aria-describedby="delete-document-description">
            <div className="confirm-icon" aria-hidden="true">!</div>
            <p className="eyebrow">REMOVE SOURCE DOCUMENT</p>
            <h2 id="delete-document-title">Delete this document?</h2>
            <p id="delete-document-description">
              <strong>{documentToDelete.filename}</strong> and its indexed passages will be permanently removed from this workspace. This action cannot be undone.
            </p>
            <div className="confirm-actions">
              <button type="button" className="button button-quiet" onClick={() => setDocumentToDelete(null)} disabled={Boolean(deletingDocumentId)}>Cancel</button>
              <button type="button" className="button button-danger" onClick={() => void deleteDocument()} disabled={Boolean(deletingDocumentId)}>
                {deletingDocumentId === documentToDelete.id ? "Removing…" : "Delete document"}
              </button>
            </div>
          </section>
        </div>
      )}

      {source && (
        <div className="source-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSource(null); }}>
          <aside className="source-panel">
            <div className="source-panel-header"><div><p className="eyebrow">CITATION {source.citation.source_id}</p><h2>Source passage</h2></div><button className="icon-button" onClick={() => setSource(null)} aria-label="Close source">×</button></div>
            <div className="source-document"><div className="pdf-icon">PDF</div><div><strong>{source.citation.filename}</strong><span>Page {source.citation.page_number}</span></div></div>
            {source.chunk
              ? <blockquote>{source.chunk.content}</blockquote>
              : <div className="source-loading">{busySource === source.citation.chunk_id ? "Loading original passage…" : "The cited passage is no longer available."}</div>}
            <div className="source-note">This passage was retrieved from the document and used as evidence for the answer.</div>
          </aside>
        </div>
      )}
    </div>
  );
}
