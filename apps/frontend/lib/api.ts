export const apiBase =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ||
  (typeof window === "undefined" ? "" : window.location.origin.replace(/\/$/, ""));

export const withApi = (path: string) => `${apiBase}${path}`;
