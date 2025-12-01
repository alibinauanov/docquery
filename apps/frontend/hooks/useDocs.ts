import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { withApi } from "@/lib/api";

export type Doc = {
  id: string;
  name: string;
  size: number;
  content_type: string;
  owner_id: string;
  created_at?: string;
};

export type DocSearchResult = Doc & {
  snippet?: string | null;
  score?: number | null;
};

export const useDocs = (token: string | null) => {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [searchResults, setSearchResults] = useState<DocSearchResult[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    if (!token) {
      setDocs([]);
      setSearchResults([]);
      return;
    }
    axios
      .get<Doc[]>(withApi("/api/documents"), { headers: { Authorization: `Bearer ${token}` } })
      .then((res) => setDocs(res.data))
      .catch(() =>
        setDocs([
          { id: "demo-1", name: "sample.pdf", size: 12345, content_type: "application/pdf", owner_id: "you" }
        ])
      );
  }, [token]);

  const upload = async (file: File): Promise<Doc | undefined> => {
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await axios.post(withApi("/api/documents/upload"), form, {
        headers: { Authorization: `Bearer ${token}` }
      });
      const created = res.data.document as Doc;
      setDocs((prev) => [...prev, created]);
      return created;
    } catch {
      const fallback = {
        id: `local-${Date.now()}`,
        name: file.name,
        size: file.size,
        content_type: file.type,
        owner_id: "you"
      };
      setDocs((prev) => [...prev, fallback]);
      return fallback;
    }
  };

  const search = async (query: string): Promise<DocSearchResult[]> => {
    if (!token || query.trim().length < 2) {
      setSearchResults([]);
      return [];
    }
    setSearching(true);
    try {
      const res = await axios.get<any[]>(withApi("/api/documents/search"), {
        params: { q: query, top_k: 10 },
        headers: token ? { Authorization: `Bearer ${token}` } : undefined
      });
      const flattened = (res.data || []).map((item: any) => ({
        ...(item.document || {}),
        snippet: item.snippet,
        score: item.score
      })) as DocSearchResult[];
      setSearchResults(flattened);
      return flattened;
    } catch (err) {
      console.error("Document search failed:", err);
      setSearchResults([]);
      return [];
    } finally {
      setSearching(false);
    }
  };

  const share = async (docId: string, userIds: string[]): Promise<boolean> => {
    if (!token) return false;
    try {
      const res = await axios.post(
        withApi(`/api/documents/${docId}/share`),
        userIds,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      // Update local doc shares if needed
      setDocs((prev) => prev.map((d) => (d.id === docId ? { ...d, shared_with: userIds } as any : d)));
      return !!res.data;
    } catch {
      return false;
    }
  };

  const displayed = useMemo(() => (searchResults.length > 0 ? searchResults : docs), [searchResults, docs]);

  return { docs: displayed, upload, search, searching, clearSearch: () => setSearchResults([]), share };
};
