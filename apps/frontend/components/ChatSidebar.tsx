type ChatThread = {
  id: string;
  title: string;
  updatedAt: number;
  messages: { content: string; role: string }[];
  docIds?: string[];
  participants?: string[];
};

type Props = {
  chats: ChatThread[];
  activeChatId: string;
  onSelectChat: (id: string) => void;
  onNewChat: () => void | Promise<void>;
  onDeleteChat: (id: string) => void | Promise<void>;
  userName?: string | null;
  userEmail?: string | null;
  onInvite?: (id: string) => void | Promise<void>;
  onSignOut?: () => void;
};

export const ChatSidebar = ({
  chats,
  activeChatId,
  onSelectChat,
  onNewChat,
  onDeleteChat,
  userName,
  userEmail,
  onInvite,
  onSignOut
}: Props) => {
  const previewText = (value: unknown) => {
    if (typeof value === "string") return value;
    try {
      return JSON.stringify(value);
    } catch {
      return "";
    }
  };

  return (
    <div className="flex h-full max-h-full w-full flex-col rounded-2xl border border-slate-200 bg-white/80 shadow-sm">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div className="text-sm font-semibold text-ink">DocQuery</div>
        <button
          onClick={onNewChat}
          title="Новый чат"
          className="flex h-8 w-8 items-center justify-center rounded-full bg-accent text-lg font-bold text-white shadow hover:bg-accentDark"
        >
          +
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-2">
        {chats.map((chat) => (
          <div
            key={chat.id}
            className={`rounded-xl border px-3 py-2 transition ${
              chat.id === activeChatId ? "border-ink bg-ink/5" : "border-slate-200 hover:border-ink"
            }`}
          >
            <div onClick={() => onSelectChat(chat.id)} className="flex cursor-pointer flex-col gap-1">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>{new Date(chat.updatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                <span>{chat.messages.length} сообщений</span>
              </div>
              <p className="truncate text-sm font-semibold text-ink">{chat.title || "Новый чат"}</p>
              {chat.participants && chat.participants.length > 0 && (
                <p className="text-[11px] text-slate-500">{chat.participants.length} участник(ов)</p>
              )}
              <p className="truncate text-xs text-slate-500">
                {previewText(chat.messages[chat.messages.length - 1]?.content) || "Без сообщений"}
              </p>
            </div>
            <div className="mt-2 flex items-center justify-end gap-2">
              {onInvite && (
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    void onInvite(chat.id);
                  }}
                  className="flex h-7 items-center justify-center rounded-full border border-slate-200 bg-white px-2 text-[11px] font-semibold text-slate-700 hover:border-ink"
                  title="Пригласить пользователей"
                >
                  Invite
                </button>
              )}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  if (confirm("Удалить этот чат? Это действие нельзя отменить.")) {
                    onDeleteChat(chat.id);
                  }
                }}
                className="flex h-7 w-7 items-center justify-center rounded-full border border-rose-200 bg-rose-50 text-rose-700 hover:border-rose-400"
                title="Удалить чат"
              >
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" className="h-4 w-4">
                  <path
                    stroke="currentColor"
                    strokeWidth="1.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M6 7h12m-9 3v6m6-6v6M9 5h6l-.6-1.2A1 1 0 0 0 13.5 3h-3a1 1 0 0 0-.9.8L9 5Zm-2 2v12a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1V7"
                  />
                </svg>
              </button>
            </div>
          </div>
        ))}
        {chats.length === 0 && <p className="text-sm text-slate-500">Начните новый чат.</p>}
      </div>

      {(userName || userEmail) && (
        <div className="flex items-center justify-between border-t border-slate-200 bg-white/90 px-4 py-3">
          <div className="text-xs text-slate-700">
            <p className="font-semibold text-ink">{userName || "Аккаунт"}</p>
            <p className="text-[11px] text-slate-500">{userEmail}</p>
          </div>
          {onSignOut && (
            <button
              onClick={onSignOut}
              className="rounded-full p-2 text-slate-500 transition hover:bg-slate-100 hover:text-ink"
              aria-label="Выйти"
            >
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" className="h-5 w-5">
                <path
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M15 16l4-4-4-4m4 4H9m0-7H6a2 2 0 00-2 2v10a2 2 0 002 2h3"
                />
              </svg>
            </button>
          )}
        </div>
      )}
    </div>
  );
};
