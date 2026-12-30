const API: string = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export type TrackItem = { trackId: number; videoId: string; title: string; reviewed: boolean; lines: number }
// text가 null이면 지운 줄이다. aiText는 AI가 처음 쓴 글이다. unsure는 AI가 약하게 들어 사람이 확인할 줄이다
export type Line = { id: number; startMs: number; endMs: number; cueType: 'dialogue' | 'sfx' | 'bgm'; speaker: string | null; aiText: string; text: string | null; unsure?: boolean }
export type Track = { trackId: number; title: string; playbackUrl: string | null; version: number; reviewed: boolean; cues: Line[] }
export type Edit = { id: number; text: string | null }

export class RequestError extends Error {
  constructor(readonly status: number) { super(`API가 ${status}로 답했다`) }
}

async function request<T>(path: string, token: string | null, method = 'GET', body?: object): Promise<T> {
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body) headers['Content-Type'] = 'application/json'
  const response = await fetch(`${API}/api/v1${path}`, { method, headers, body: body && JSON.stringify(body), signal: AbortSignal.timeout(15_000) }).catch(() => null)
  if (!response?.ok) throw new RequestError(response?.status ?? 0)
  return response.json()
}

export const login = async (password: string) => (await request<{ token: string }>('/login', null, 'POST', { account: 'admin', password })).token
export const fetchTracks = (token: string, page: number) => request<{ items: TrackItem[]; next_page: number | null }>(`/admin/captions?page=${page}`, token)
export const fetchTrack = (token: string, id: number) => request<Track>(`/admin/captions/${id}`, token)
export const saveTrack = (token: string, { trackId, version }: Track, edits: Edit[], reviewed: boolean) =>
  request<Track>(`/admin/captions/${trackId}`, token, 'PUT', { version, edits, reviewed })
