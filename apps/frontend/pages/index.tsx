import Head from "next/head";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSession, signIn, signOut } from "next-auth/react";
import { ChatPanel } from "@/components/ChatPanel";
import { ChatSidebar } from "@/components/ChatSidebar";
import { FilesModal } from "@/components/FilesModal";
import { useSessions } from "@/hooks/useSessions";

type ChatMessage = { id: string; role: "user" | "assistant" | "peer"; content: string; ts: number; trace?: any };
type ChatThread = {
  id: string;
  title: string;
  messages: ChatMessage[];
  updatedAt: number;
  docIds?: string[];
  participants?: string[];
  ownerId?: string;
};

const STORAGE_KEY = "docquery-chats";

const hasUserMessages = (chat: ChatThread) => chat.messages?.some((m) => m.role === "user");

const createNewChat = (
  opts?: Partial<Pick<ChatThread, "id" | "title" | "participants" | "ownerId">>
): ChatThread => ({
  id:
    opts?.id ??
    (typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `chat-${Date.now()}`),
  title: opts?.title ?? "Новый чат",
  updatedAt: Date.now(),
  docIds: [],
  participants: opts?.participants ?? [],
  ownerId: opts?.ownerId,
  messages: [
    {
      id: "welcome",
      role: "assistant",
      content: "Здравствуйте! Загрузите PDF и задайте вопрос. Я верну структурированный ответ и сущности.",
      ts: Date.now()
    }
  ]
});

export default function Home() {
  const { data: session, status } = useSession();
  const token = session?.appJwt ?? null;
  const devLoginEnabled = process.env.NEXT_PUBLIC_ENABLE_DEV_LOGIN !== "false";
  
  // Debug logging
  useEffect(() => {
    console.log('[Home] Auth status:', status);
    console.log('[Home] Session:', session);
    console.log('[Home] Token present:', !!token);
  }, [status, session, token]);
  
  const { sessions, loading: sessionsLoading, createSession, invite, remove, addMessage, getSessionWithMessages } = useSessions(token);

  const [chats, setChats] = useState<ChatThread[]>([]);
  const [activeChatId, setActiveChatId] = useState<string | null>(null);
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [showFiles, setShowFiles] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(420);
  const sidebarRef = useRef<HTMLDivElement | null>(null);
  const hydratedRef = useRef(false);
  const lastSyncedSessionIds = useRef<string>("");

const sanitizeChats = (items: ChatThread[]): ChatThread[] => {
  const byId = new Map<string, ChatThread>();
  for (const chat of items) {
    const key = chat.id;
    if (byId.has(key)) continue;
    byId.set(key, { ...chat, messages: chat.messages || [], updatedAt: chat.updatedAt || Date.now() });
  }
  return Array.from(byId.values()).sort((a, b) => b.updatedAt - a.updatedAt);
};

  // Load chats from localStorage once
  useEffect(() => {
    if (typeof window === "undefined") return;
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored) {
      try {
        const parsed = JSON.parse(stored) as ChatThread[];
        const cleaned = sanitizeChats(parsed);
        setChats(cleaned);
        setActiveChatId(cleaned[0]?.id ?? null);
        setSelectedDocs(cleaned[0]?.docIds ?? []);
        return;
      } catch {
        // ignore
      }
    }
    setChats([]);
    setActiveChatId(null);
    setSelectedDocs([]);
    hydratedRef.current = true;
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined" && hydratedRef.current) {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(chats));
    }
  }, [chats]);

  // Sync chats with backend collaborative sessions when authenticated
  // Only sync metadata (title, participants), NOT messages - those load on demand
  useEffect(() => {
    if (status !== "authenticated" || sessionsLoading) return;
    if (!token) return;
    
    // Check if session IDs actually changed
    const currentSessionIds = sessions.map(s => s.id).sort().join(',');
    if (currentSessionIds === lastSyncedSessionIds.current) return;
    
    setChats((prev) => {
      const existing = new Map(prev.map((c) => [c.id, c]));
      const merged = sessions.map((s) => {
        const found = existing.get(s.id);
        if (found) {
          // Update existing chat metadata only, keep existing messages
          return { ...found, title: s.title, participants: s.participants, ownerId: s.owner_id };
        }
        // Create new empty chat for server session - messages will load when user selects it
        return createNewChat({ id: s.id, title: s.title, participants: s.participants, ownerId: s.owner_id });
      });
      const localOnly = prev.filter((c) => !sessions.find((s) => s.id === c.id));
      const combined = [...merged, ...localOnly];
      
      // Avoid duplicates - only update if actually different
      const prevIds = prev.map(c => c.id).sort().join(',');
      const combinedIds = combined.map(c => c.id).sort().join(',');
      if (prevIds === combinedIds) {
        return prev;
      }
      
      lastSyncedSessionIds.current = currentSessionIds;
      return sanitizeChats(combined);
    });
  }, [sessions, status, token, sessionsLoading]);

  // Load messages from backend when switching to a shared chat
  useEffect(() => {
    if (!activeChatId || !token || status !== "authenticated") return;
    
    const activeChat = chats.find((c) => c.id === activeChatId);
    if (!activeChat) return;
    
    // Check if this is a shared session (has participants from server)
    const isSharedSession = activeChat.participants && activeChat.participants.length > 0;
    if (!isSharedSession) return;
    
    // Only load if messages are empty (not loaded yet)
    if (activeChat.messages && activeChat.messages.length > 1) return; // >1 because welcome message exists
    
    // Load messages from server
    const loadMessages = async () => {
      const sessionData = await getSessionWithMessages(activeChatId);
      if (sessionData && sessionData.messages && sessionData.messages.length > 0) {
        setChats((prev) =>
          prev.map((c) =>
            c.id === activeChatId
              ? { ...c, messages: sessionData.messages.map((m: any) => ({ id: m.id, role: m.role, content: m.content, ts: m.ts })) }
              : c
          )
        );
      }
    };
    
    loadMessages();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeChatId, token, status]);

  useEffect(() => {
    if (!activeChatId && chats.length > 0) {
      setActiveChatId(chats[0].id);
      setSelectedDocs(chats[0].docIds ?? []);
    } else if (activeChatId && !chats.find((c) => c.id === activeChatId) && chats.length > 0) {
      setActiveChatId(chats[0].id);
      setSelectedDocs(chats[0].docIds ?? []);
    }
  }, [activeChatId, chats]);

  const activeChat = useMemo(() => chats.find((c) => c.id === activeChatId) || chats[0], [chats, activeChatId]);

  const handleUpdateChat = async (updated: ChatThread) => {
    setChats((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    setSelectedDocs(updated.docIds ?? []);
    
    // Save new messages to database if authenticated and it's a shared session
    if (status === "authenticated" && token && updated.participants && updated.participants.length > 0) {
      const existingChat = chats.find((c) => c.id === updated.id);
      if (existingChat) {
        // Find new messages that aren't in the existing chat
        const newMessages = updated.messages.filter(
          (newMsg) => !existingChat.messages.find((oldMsg) => oldMsg.id === newMsg.id)
        );
        
        // Save each new message to the backend (non-blocking)
        for (const msg of newMessages) {
          addMessage(updated.id, msg.role, msg.content, msg.ts).catch(err => {
            console.error('Failed to save message:', err);
          });
        }
      }
    }
  };

  const handleNewChat = async () => {
    let freshSessionId: string | undefined;
    let participants: string[] | undefined;
    if (status === "authenticated" && token) {
      const created = await createSession("Новый чат");
      if (created) {
        freshSessionId = created.id;
        participants = created.participants;
      }
    }
    const fresh = createNewChat({ id: freshSessionId, participants });
    setChats((prev) => [fresh, ...prev]);
    setActiveChatId(fresh.id);
    setSelectedDocs([]);
  };

  const toggleDoc = (id: string) => {
    setSelectedDocs((prev) => {
      const updated = prev.includes(id) ? prev.filter((docId) => docId !== id) : [...prev, id];
      if (activeChat) {
        const patched = { ...activeChat, docIds: updated, updatedAt: Date.now() };
        handleUpdateChat(patched);
      }
      return updated;
    });
  };

  const startResize = (event: React.MouseEvent<HTMLDivElement>) => {
    event.preventDefault();
    const min = 280;
    const max = 600;
    const handleMove = (e: MouseEvent) => {
      const rect = sidebarRef.current?.getBoundingClientRect();
      if (!rect) return;
      const newWidth = Math.min(max, Math.max(min, e.clientX - rect.left));
      setSidebarWidth(newWidth);
    };
    const handleUp = () => {
      window.removeEventListener("mousemove", handleMove);
      window.removeEventListener("mouseup", handleUp);
    };
    window.addEventListener("mousemove", handleMove);
    window.addEventListener("mouseup", handleUp);
  };

  const handleInvite = async (sessionId: string) => {
    const input = prompt("Введите ID пользователей через запятую") || "";
    const ids = input
      .split(",")
      .map((id) => id.trim())
      .filter(Boolean);
    if (ids.length === 0) return;
    await invite(sessionId, ids);
  };

  return (
    <>
      <Head>
        <title>DocQuery</title>
      </Head>
      <main className="flex h-screen w-full flex-col gap-0 bg-slate-50">
        <section className="flex h-full w-full gap-0 px-2 py-2 lg:px-4 lg:py-4">
          {status === "authenticated" ? (
            <>
              <div
                ref={sidebarRef}
                className="relative h-full overflow-hidden pr-2"
                style={{ width: `${sidebarWidth}px`, minWidth: "280px", maxWidth: "600px" }}
              >
                <ChatSidebar
                  chats={chats}
                  activeChatId={activeChat?.id || ""}
                  onSelectChat={(id) => {
                    setActiveChatId(id);
                    const found = chats.find((c) => c.id === id);
                    setSelectedDocs(found?.docIds ?? []);
                  }}
                  onNewChat={handleNewChat}
                  onDeleteChat={async (id) => {
                    if (!id) return;
                    
                    const isShared = status === "authenticated" && token && sessions.some((s) => s.id === id);
                    
                    // Delete from server first if it's a shared session
                    if (isShared) {
                      const ok = await remove(id);
                      if (!ok) {
                        alert("Не удалось удалить чат на сервере. Попробуйте позже.");
                        return; // Don't delete locally if server delete failed
                      }
                    }
                    
                    // Delete locally
                    const snapshot = [...chats];
                    const updated = snapshot.filter((c) => c.id !== id);
                    
                    if (updated.length === 0) {
                      // If no chats left, create a new one
                      const newChat = createNewChat({});
                      setChats([newChat]);
                      setActiveChatId(newChat.id);
                      setSelectedDocs([]);
                    } else {
                      const nextChat = activeChatId === id ? updated[0] : updated.find((c) => c.id === activeChatId) || updated[0];
                      setChats(updated);
                      setActiveChatId(nextChat?.id ?? null);
                      setSelectedDocs(nextChat?.docIds ?? []);
                    }
                  }}
                  userName={session?.user?.name || session?.user?.email}
                  userEmail={session?.user?.email || ""}
                  onInvite={handleInvite}
                  onSignOut={() => signOut()}
                />
                <div
                  className="absolute right-0 top-0 h-full w-2 cursor-col-resize"
                  onMouseDown={startResize}
                  title="Тянуть, чтобы менять ширину"
                />
              </div>

              <div className="flex h-full flex-1 flex-col rounded-2xl border border-slate-200 bg-white/80 p-6 shadow-sm">
                {activeChat ? (
                  <ChatPanel
                    token={token}
                    chat={activeChat}
                    selectedDocumentIds={selectedDocs}
                    sessionId={activeChat.id}
                    onUpdateChat={handleUpdateChat}
                    onOpenFiles={() => setShowFiles(true)}
                  />
                ) : (
                  <p className="text-sm text-slate-600">Создайте новый чат, чтобы начать.</p>
                )}
              </div>
            </>
          ) : (
            <div className="flex h-full w-full items-center justify-center">
              <div className="w-full max-w-2xl rounded-3xl border border-dashed border-slate-300 bg-white/90 p-10 text-center shadow-sm">
                <div className="space-y-4">
                  <p className="text-xl font-semibold text-ink">Войдите, чтобы работать с чатами и файлами.</p>
                  <p className="text-sm text-slate-600">
                    Здесь появятся ваши диалоги и история, когда вы авторизуетесь.
                  </p>
                  <div className="flex justify-center">
                    <button
                      className="rounded-full bg-ink px-5 py-3 text-sm font-semibold text-white shadow hover:bg-accentDark"
                      onClick={() => signIn("google")}
                    >
                      Sign in with Google
                    </button>
                    {devLoginEnabled && (
                      <button
                        className="ml-3 rounded-full border border-slate-200 px-5 py-3 text-sm font-semibold text-ink shadow hover:border-ink"
                        onClick={() => signIn("credentials", { email: "dev@local", name: "Dev User", redirect: false })}
                      >
                        Dev login
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>
      </main>
      <FilesModal
        open={showFiles}
        onClose={() => setShowFiles(false)}
        token={token}
        selected={selectedDocs}
        onToggle={toggleDoc}
      />
    </>
  );
}
