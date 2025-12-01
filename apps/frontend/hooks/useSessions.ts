import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { withApi } from "@/lib/api";

export type SessionMeta = {
  id: string;
  title: string;
  owner_id: string;
  participants: string[];
  created_at: string;
};

export const useSessions = (token: string | null) => {
  const [sessions, setSessions] = useState<SessionMeta[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchSessions = useCallback(() => {
    if (!token) {
      setSessions([]);
      return;
    }
    setLoading(true);
    axios
      .get<SessionMeta[]>(withApi("/api/sessions"), { headers: { Authorization: `Bearer ${token}` } })
      .then((res) => setSessions(res.data))
      .catch(() => setSessions([]))
      .finally(() => setLoading(false));
  }, [token]);

  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  const createSession = useCallback(
    async (title?: string): Promise<SessionMeta | undefined> => {
      if (!token) return;
      try {
        const res = await axios.post<SessionMeta>(
          withApi("/api/sessions"),
          { title },
          { headers: { Authorization: `Bearer ${token}` } }
        );
        setSessions((prev) => [res.data, ...prev]);
        return res.data;
      } catch {
        return undefined;
      }
    },
    [token]
  );

  const invite = useCallback(
    async (sessionId: string, userIds: string[]): Promise<boolean> => {
      if (!token) return false;
      try {
        await axios.post(
          withApi(`/api/sessions/${sessionId}/invite`),
          { user_ids: userIds },
          { headers: { Authorization: `Bearer ${token}` } }
        );
        return true;
      } catch {
        return false;
      }
    },
    [token]
  );

  const remove = useCallback(
    async (sessionId: string): Promise<boolean> => {
      if (!token) return false;
      try {
        await axios.delete(withApi(`/api/sessions/${sessionId}`), { headers: { Authorization: `Bearer ${token}` } });
        setSessions((prev) => prev.filter((s) => s.id !== sessionId));
        return true;
      } catch {
        return false;
      }
    },
    [token]
  );

  const addMessage = useCallback(
    async (sessionId: string, role: string, content: string, ts: number): Promise<boolean> => {
      if (!token) return false;
      try {
        await axios.post(
          withApi(`/api/sessions/${sessionId}/messages`),
          { role, content, ts },
          { headers: { Authorization: `Bearer ${token}` } }
        );
        return true;
      } catch (err) {
        console.error("Failed to add message:", err);
        return false;
      }
    },
    [token]
  );

  const getSessionWithMessages = useCallback(
    async (sessionId: string): Promise<SessionMeta & { messages: Array<{ id: string; role: string; content: string; ts: number }> } | null> => {
      if (!token) return null;
      try {
        const res = await axios.get(withApi(`/api/sessions/${sessionId}`), { headers: { Authorization: `Bearer ${token}` } });
        return res.data;
      } catch {
        return null;
      }
    },
    [token]
  );

  return { sessions, loading, createSession, invite, remove, refresh: fetchSessions, addMessage, getSessionWithMessages };
};
