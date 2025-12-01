import { DocumentList } from "@/components/DocumentList";

type Props = {
  open: boolean;
  onClose: () => void;
  token: string | null;
  selected: string[];
  onToggle: (id: string) => void;
};

export const FilesModal = ({ open, onClose, token, selected, onToggle }: Props) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4">
      <div className="w-full max-w-3xl rounded-2xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <p className="text-xs uppercase tracking-widest text-slate-500">Файлы</p>
            <p className="text-sm text-slate-700">Выберите документы для текущего чата</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-full border border-slate-200 px-3 py-1 text-xs font-semibold text-slate-700 hover:border-ink"
          >
            Закрыть
          </button>
        </div>
        <div className="max-h-[70vh] overflow-y-auto p-5">
          <DocumentList token={token} selected={selected} onToggle={onToggle} />
        </div>
      </div>
    </div>
  );
};
