import { useEffect, useMemo, useState } from "react";
import { DocSearchResult, useDocs } from "@/hooks/useDocs";

type Props = {
  token: string | null;
  selected: string[];
  onToggle: (id: string) => void;
};

export const DocumentList = ({ token, selected, onToggle }: Props) => {
  const { docs, upload, search, searching, clearSearch, share } = useDocs(token);
  const [query, setQuery] = useState("");
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);

  useEffect(() => {
    if (query.trim().length < 2) {
      clearSearch();
      return;
    }
    const handle = setTimeout(() => {
      void search(query.trim());
    }, 250);
    return () => clearTimeout(handle);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  const handleUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files ? Array.from(event.target.files) : [];
    if (!files.length) return;
    setUploading(true);
    setProgress(`0 / ${files.length}`);
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const newDoc = await upload(file);
      setProgress(`${i + 1} / ${files.length}`);
      if (newDoc?.id) {
        onToggle(newDoc.id);
      }
    }
    setUploading(false);
    setProgress(null);
    event.target.value = "";
  };

  const handleShare = async (docId: string) => {
    const input = prompt("ID пользователей через запятую") || "";
    const ids = input
      .split(",")
      .map((id) => id.trim())
      .filter(Boolean);
    if (ids.length === 0) return;
    const ok = await share(docId, ids);
    if (!ok) alert("Не удалось расшарить документ");
  };

  const renderedDocs = useMemo(() => docs, [docs]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="rounded-full bg-ink px-4 py-2 text-sm font-semibold text-white shadow transition hover:bg-accentDark cursor-pointer">
          Загрузить PDF
          <input type="file" accept="application/pdf" multiple className="hidden" onChange={handleUpload} />
        </label>
        <div className="flex items-center gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск по содержимому..."
            className="w-48 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs outline-none focus:border-accent"
          />
          {query && (
            <button
              onClick={() => setQuery("")}
              className="text-xs text-slate-500 underline"
            >
              Сбросить
            </button>
          )}
        </div>
        <span className="text-xs text-slate-500">
          {searching ? "Поиск..." : `${renderedDocs.length} файлов`}
          {uploading && progress ? ` · Загрузка ${progress}` : ""}
        </span>
      </div>

      <div className="space-y-2">
        {renderedDocs.map((doc: DocSearchResult) => (
          <div
            key={doc.id}
            onClick={() => onToggle(doc.id)}
            className={`flex cursor-pointer flex-col gap-2 rounded-xl border px-4 py-3 text-sm transition ${
              selected.includes(doc.id) ? "border-accent bg-accent/10" : "border-slate-200 bg-white/70"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="font-medium text-ink">{doc.name}</p>
                <p className="text-xs text-slate-500">
                  {doc.size} bytes · {doc.content_type}
                  {doc.created_at ? ` · ${new Date(doc.created_at).toLocaleDateString()}` : ""}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {typeof doc.score === "number" && (
                  <span className="rounded-full bg-emerald-50 px-3 py-1 text-[10px] font-semibold text-emerald-700">
                    score {doc.score.toFixed(2)}
                  </span>
                )}
                <span className="text-[10px] uppercase tracking-wide text-slate-500">owner {doc.owner_id}</span>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    void handleShare(doc.id);
                  }}
                  className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-semibold text-slate-700 hover:border-ink"
                  title="Поделиться документом"
                >
                  Share
                </button>
              </div>
            </div>
            {doc.snippet && <p className="text-xs text-slate-600 line-clamp-2">{doc.snippet}</p>}
          </div>
        ))}
        {renderedDocs.length === 0 && <p className="text-sm text-slate-500">Нет документов</p>}
      </div>
    </div>
  );
};
