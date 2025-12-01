import { useEffect, useMemo, useState, useCallback, useRef } from "react";
import axios from "axios";
import { withApi } from "@/lib/api";
import { useRealtimeSession } from "@/hooks/useRealtimeSession";
import { EntityChart, TableDataChart } from "./EntityChart";

type ChatMessage = {
  id: string;
  role: "user" | "assistant" | "peer";
  content: string;
  ts: number;
  trace?: any;
};

type ChatThread = {
  id: string;
  title: string;
  messages: ChatMessage[];
  updatedAt: number;
  docIds?: string[];
};

type Props = {
  token: string | null;
  chat: ChatThread;
  selectedDocumentIds: string[];
  sessionId: string;
  onUpdateChat: (chat: ChatThread) => void;
  onOpenFiles: () => void;
};

const defaultSuggestions = [
  "Сделай краткое резюме",
  "Выдели ключевые сущности",
  "Какие даты и имена упомянуты?",
  "Сформируй письмо по содержанию"
];

export const ChatPanel = ({ token, chat, selectedDocumentIds, sessionId, onUpdateChat, onOpenFiles }: Props) => {
  const [question, setQuestion] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [liveEvents, setLiveEvents] = useState<ChatMessage[]>([]);
  const hideTimer = useRef<NodeJS.Timeout | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const clientIdRef = useRef<string>(
    typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `client-${Date.now()}`
  );

  const messages = chat.messages;

  const persistMessages = (msgs: ChatMessage[]) => {
    const updated: ChatThread = {
      ...chat,
      messages: msgs,
      updatedAt: Date.now(),
      docIds: selectedDocumentIds,
      title:
        chat.title === "Новый чат" && msgs.find((m) => m.role === "user")
          ? (msgs.find((m) => m.role === "user")?.content.slice(0, 42) || "Новый чат")
          : chat.title
    };
    onUpdateChat(updated);
  };

  // Auto scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveEvents, isSending]);

  // Keep local view of messages synced with selected chat
  useEffect(() => {
    setQuestion("");
  }, [chat.id]);

  const wsHandler = useCallback(
    (payload: any) => {
      if (typeof payload !== "object" || payload.chatId !== chat.id || !payload.content) return;
      // Stream agent events from backend over WS
      if (payload.role === "assistant" && payload.type) {
        const label = payload.type === "final" ? "Ответ готов" : `Шаг: ${payload.type}`;
        const content =
          typeof payload.content === "string" && payload.content.trim().length > 0
            ? payload.content
            : label;
        const eventMsg: ChatMessage = {
          id: `${Date.now()}-${payload.type}`,
          role: "assistant",
          content,
          ts: payload.ts || Date.now(),
          trace: payload.trace
        };
        setLiveEvents((prev) => {
          const next = [...prev, eventMsg];
          return next.slice(-8);
        });
        if (payload.type === "final") {
          setLiveEvents([]);
        }
        return;
      }
      if (payload.clientId && payload.clientId === clientIdRef.current) return;
      const peerMsg: ChatMessage = {
        id: `${Date.now()}-peer`,
        role: "peer",
        content: typeof payload.content === "string" ? payload.content : JSON.stringify(payload.content),
        ts: payload.ts || Date.now()
      };
      persistMessages([...messages, peerMsg]);
    },
    [chat.id, messages]
  );

  const { send } = useRealtimeSession(sessionId, token, wsHandler);

  const handleSend = async (prompt?: string) => {
    const content = prompt ?? question;
    if (!content || isSending) return;
    const userMsg: ChatMessage = { id: `${Date.now()}-user`, role: "user", content, ts: Date.now() };
    persistMessages([...messages, userMsg]);
    setQuestion("");
    setIsSending(true);
    setLiveEvents([]);
    send?.(
      JSON.stringify({
        type: "chat",
        chatId: chat.id,
        role: "user",
        content,
        ts: Date.now(),
        clientId: clientIdRef.current
      })
    );

    try {
      const res = await axios.post(
        withApi("/api/queries"),
        { question: content, session_id: sessionId, document_ids: selectedDocumentIds },
        { headers: token ? { Authorization: `Bearer ${token}` } : undefined }
      );
      const assistantMsg: ChatMessage = {
        id: `${Date.now()}-assistant-final`,
        role: "assistant",
        content: typeof res.data.answer === "string" ? res.data.answer : JSON.stringify(res.data.answer),
        ts: Date.now(),
        trace: res.data.agent_trace
      };
      const next = [...messages, userMsg, assistantMsg];
      persistMessages(next);
    } catch (err: any) {
      console.error("Query failed:", err);
      const errorMsg = err?.response?.data?.detail || err?.message || "Неизвестная ошибка";
      const fallback: ChatMessage = {
        id: `${Date.now()}-assistant-error`,
        role: "assistant",
        content: `Ошибка: ${errorMsg}. ${!token ? "Токен отсутствует - попробуйте выйти и войти заново." : ""}`,
        ts: Date.now()
      };
      persistMessages([...messages, userMsg, fallback]);
    } finally {
      setIsSending(false);
    }
  };

  const exportToPdf = async () => {
    try {
      const { jsPDF } = await import("jspdf");
      const doc = new jsPDF();
      
      const pageWidth = doc.internal.pageSize.getWidth();
      const pageHeight = doc.internal.pageSize.getHeight();
      const margin = 20;
      const maxWidth = pageWidth - 2 * margin;
      let yPosition = margin;

      // Title
      doc.setFontSize(18);
      doc.setFont("helvetica", "bold");
      doc.text("Экспорт диалога", margin, yPosition);
      yPosition += 10;

      doc.setFontSize(10);
      doc.setFont("helvetica", "normal");
      doc.text(`Дата: ${new Date().toLocaleString("ru-RU")}`, margin, yPosition);
      yPosition += 15;

      // Messages
      doc.setFontSize(11);
      for (const msg of messages) {
        const role = msg.role === "assistant" ? "ИИ" : msg.role === "peer" ? "Собеседник" : "Вы";
        
        // Check if we need a new page
        if (yPosition > pageHeight - 30) {
          doc.addPage();
          yPosition = margin;
        }

        // Role header
        doc.setFont("helvetica", "bold");
        doc.text(`${role}:`, margin, yPosition);
        yPosition += 6;

        // Message content
        doc.setFont("helvetica", "normal");
        const lines = doc.splitTextToSize(msg.content, maxWidth);
        for (const line of lines) {
          if (yPosition > pageHeight - 20) {
            doc.addPage();
            yPosition = margin;
          }
          doc.text(line, margin, yPosition);
          yPosition += 5;
        }
        yPosition += 5;
      }

      doc.save(`chat-${chat.id}-${Date.now()}.pdf`);
    } catch (error) {
      console.error("PDF export failed:", error);
      alert("Ошибка при экспорте в PDF");
    }
  };

  const lastTrace = useMemo(() => {
    const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant" && m.trace);
    return lastAssistant?.trace;
  }, [messages]);

  const entities: string[] = lastTrace?.analysis?.entities || [];
  const tables: string[] = lastTrace?.analysis?.tables || [];

  const entityStats = useMemo(() => {
    const counts: Record<string, number> = {};
    entities.forEach((e) => {
      counts[e] = (counts[e] || 0) + 1;
    });
    const entries = Object.entries(counts).map(([name, count]) => ({ name, count }));
    return entries.sort((a, b) => b.count - a.count).slice(0, 10);
  }, [entities]);

  const normalizeContent = (value: unknown): string => {
    if (typeof value === "string") return value;
    try {
      return JSON.stringify(value, null, 2);
    } catch {
      return String(value);
    }
  };

  const renderContent = (raw: unknown) => {
    const content = normalizeContent(raw);
    const parts = content.split(/(\*\*.*?\*\*)/g);
    return (
      <div className="leading-relaxed whitespace-pre-wrap">
        {parts.map((part, idx) =>
          part.startsWith("**") && part.endsWith("**") ? (
            <strong key={idx} className="font-semibold">
              {part.slice(2, -2)}
            </strong>
          ) : (
            <span key={idx}>{part}</span>
          )
        )}
      </div>
    );
  };

  const renderMessage = (msg: ChatMessage) => {
    const align = msg.role === "assistant" ? "justify-end" : "justify-start";
    const bubbleStyle =
      msg.role === "assistant"
        ? "bg-emerald-50 text-ink"
        : msg.role === "peer"
          ? "bg-blue-50 text-blue-900"
          : "bg-white text-slate-800 border border-slate-100";
    const label = msg.role === "assistant" ? "ИИ" : msg.role === "peer" ? "Собеседник" : "Вы";
    return (
      <div key={msg.id} className={`flex ${align}`}>
        <div className={`max-w-4xl rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${bubbleStyle}`}>
          <div className="mb-1 text-[11px] uppercase tracking-wide text-slate-500">{label}</div>
          {renderContent(msg.content)}
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-full flex-col gap-4">
      {/* Header with export button */}
      <div className="flex-shrink-0 flex items-center justify-between">
        <div />
        <div className="flex items-center gap-2">
          <button
            onClick={exportToPdf}
            className="rounded-full border border-slate-200 bg-white p-2 text-slate-600 shadow-sm transition hover:border-ink hover:text-ink"
            title="Скачать PDF"
          >
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" className="h-4 w-4">
              <path
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 3v12m0 0l-4-4m4 4 4-4M6 19h12"
              />
            </svg>
          </button>
        </div>
      </div>

      {/* Main chat container with scrolling */}
      <div className="flex-1 min-h-0 flex flex-col rounded-2xl border border-slate-200 bg-white/70 overflow-hidden">
        {/* Messages area with scroll */}
        <div className="flex-1 overflow-y-auto p-4">
          <div className="space-y-3">
            {liveEvents.map((msg) => (
              <div key={msg.id} className="flex justify-end">
                <div className="max-w-4xl rounded-2xl bg-emerald-50 px-4 py-2 text-xs font-semibold text-emerald-700 shadow-sm">
                  {renderContent(msg.content)}
                </div>
              </div>
            ))}
            {messages.filter((m) => m.role !== "peer").map((msg) => renderMessage(msg))}
            {isSending && (
              <div className="flex justify-end">
                <div className="flex items-center gap-2 rounded-2xl bg-emerald-50 px-4 py-2 text-xs font-semibold text-emerald-700 shadow-sm">
                  Генерируем ответ
                  <span className="typing-dots" aria-label="loading">
                    <span />
                    <span />
                    <span />
                  </span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Analysis sections with their own scroll */}
        {(entities.length > 0 || tables.length > 0) && (
          <div className="flex-shrink-0 border-t border-slate-200 max-h-80 overflow-y-auto">
            <div className="p-4 space-y-3">
              {entities.length > 0 && (
                <div className="rounded-2xl border border-slate-200 bg-white/90 p-4">
                  <details className="[transition:all_0.25s_ease] open:pb-2" open>
                    <summary className="cursor-pointer text-xs uppercase tracking-widest text-slate-500">
                      Сущности
                    </summary>
                    <div className="mt-2 flex flex-wrap gap-2 animate-fade-in">
                      {entities.map((e, idx) => (
                        <span
                          key={`${e}-${idx}`}
                          className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800"
                        >
                          {e}
                        </span>
                      ))}
                    </div>
                    {entityStats.length > 0 && (
                      <div className="mt-4 space-y-2">
                        {entityStats.map((item) => (
                          <div key={item.name}>
                            <div className="flex items-center justify-between text-[11px] text-slate-600">
                              <span className="truncate">{item.name}</span>
                              <span className="font-semibold">{item.count}</span>
                            </div>
                            <div className="h-2 w-full overflow-hidden rounded-full bg-emerald-100">
                              <div
                                className="h-2 rounded-full bg-emerald-500"
                                style={{ width: `${Math.min(100, item.count * 20)}%` }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </details>
                </div>
              )}

              {lastTrace?.analysis && (entities.length > 0 || tables.length > 0) && (
                <div className="rounded-2xl border border-slate-200 bg-white/90 overflow-hidden">
                  <details className="[transition:all_0.25s_ease]" open>
                    <summary className="cursor-pointer text-xs uppercase tracking-widest text-slate-500 p-4">
                      Визуализация данных
                    </summary>
                    <div className="px-4 pb-4 overflow-x-auto">
                      {entities.length > 0 && (
                        <div className="mb-6 min-w-[600px]">
                          <h4 className="text-sm font-semibold mb-3">
                            Распределение сущностей
                          </h4>
                          <div className="w-full">
                            <EntityChart data={lastTrace.analysis} type="bar" />
                          </div>
                        </div>
                      )}
                      {tables.length > 0 && (
                        <div className="w-full min-w-[600px]">
                          <TableDataChart tables={tables} />
                        </div>
                      )}
                    </div>
                  </details>
                </div>
              )}

              {tables.length > 0 && (
                <div className="rounded-2xl border border-slate-200 bg-white/90 overflow-hidden">
                  <details className="[transition:all_0.25s_ease]">
                    <summary className="cursor-pointer text-xs uppercase tracking-widest text-slate-500 p-4">
                      Таблицы / структурированные данные
                    </summary>
                    <div className="px-4 pb-4">
                      <div className="grid gap-2 md:grid-cols-2">
                        {tables.map((t, idx) => (
                          <div key={`${t}-${idx}`} className="rounded-xl border border-slate-200 bg-white/60 p-3 text-xs text-slate-700">
                            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">Таблица {idx + 1}</div>
                            <pre className="whitespace-pre-wrap break-words text-[11px] leading-relaxed">{t}</pre>
                          </div>
                        ))}
                      </div>
                    </div>
                  </details>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Input area */}
      <div className="flex-shrink-0 rounded-2xl border border-slate-200 bg-white/80 p-3 shadow-sm">
        <div className="flex items-center gap-2">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            onFocus={() => {
              if (hideTimer.current) clearTimeout(hideTimer.current);
              setShowSuggestions(true);
            }}
            onBlur={() => {
              hideTimer.current = setTimeout(() => setShowSuggestions(false), 150);
            }}
            className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-accent focus:ring-0"
            placeholder="Например: выдели ключевые сущности и предложи письмо"
            disabled={isSending}
          />
          <button
            onClick={() => handleSend()}
            disabled={isSending}
            className="flex h-11 w-12 items-center justify-center rounded-xl bg-accent text-white shadow-md transition hover:bg-accentDark disabled:opacity-60"
            title="Отправить"
          >
            {isSending ? (
              <span className="text-xs">...</span>
            ) : (
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" className="h-5 w-5">
                <path
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M5 12h11.5m0 0L13 7.5M16.5 12 13 16.5"
                />
              </svg>
            )}
          </button>
        </div>
        <div className="mt-3 flex justify-start">
          <button
            onClick={onOpenFiles}
            className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-ink shadow-sm transition hover:border-ink"
          >
            Файлы ({selectedDocumentIds.length})
          </button>
        </div>
        {showSuggestions && (
          <div className="mt-3 flex flex-wrap gap-2 transition-all duration-200 ease-out animate-fade-in">
            {defaultSuggestions.map((chip) => (
              <button
                key={chip}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  setQuestion(chip);
                  setShowSuggestions(false);
                }}
                className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:border-ink hover:text-ink"
              >
                {chip}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
