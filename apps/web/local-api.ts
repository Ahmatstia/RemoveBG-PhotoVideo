export const API = process.env.NODE_ENV === "development" ? "http://127.0.0.1:7860" : "";

export async function mutationToken() {
  const res = await fetch(API + "/api/session-token", { cache: "no-store" });
  if (!res.ok) throw new Error("Tidak bisa memverifikasi sesi lokal.");
  return (await res.json() as {token: string}).token;
}

export async function apiFetch(url: string, init?: RequestInit) {
  if (!init?.method || ["GET", "HEAD"].includes(init.method)) return fetch(url, init);
  const headers = new Headers(init.headers);
  headers.set("X-MyTools-Token", await mutationToken());
  return fetch(url, { ...init, headers });
}
