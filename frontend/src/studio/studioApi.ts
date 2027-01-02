import { ApiError } from '../data/api'
import { session } from '../data/session'
import type { Video } from '../data/types'

// 크리에이터 스튜디오의 영상 올리기 API(backend/src/modules/upload/router.py, prefix /api/v1/studio/videos).
// 1) POST /studio/videos 로 영상 줄을 만들고 S3에 올릴 주소를 받는다 → 2) 그 주소로 파일을 multipart POST
// → 3) POST /studio/videos/{id}/uploaded 로 다 올렸다고 알린다 → 서버가 변환과 AI 해설·자막을 만든다(status: processing → review)
// → 4) POST /studio/videos/{id}/publish 로 공개한다.
// 서버 주소(VITE_API_URL)가 없으면 서버 없이 화면만 보는 모드라서 진행을 흉내 낸다.

const API: string | undefined = import.meta.env.VITE_API_URL
export const STUDIO_SAMPLE = API === undefined
export const MAX_BYTES = 2 * 1024 ** 3 // 서버와 같은 한도(2GB)

export type StudioStatus = 'uploading' | 'processing' | 'review' | 'published' | 'failed' | 'hidden' // hidden은 관리자가 내린 것이다
export type StudioVideo = { video_id: string; title: string; status: StudioStatus; fail_reason: string | null }
// 서버는 영상 정보(I1)를 모두 준다. 목록 화면이 쓴다
export type MyVideo = Video & StudioVideo
type Upload = { video_id: string; url: string; fields: Record<string, string>; expires_at: string }

async function request<T>(path: string, body?: object, method?: 'PATCH' | 'DELETE', timeout = 15_000): Promise<T> {
  const token = session.get()?.token
  const response = await fetch(`${API}/api/v1${path}`, {
    signal: AbortSignal.timeout(timeout),
    method: method ?? (body ? 'POST' : 'GET'),
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body && { 'Content-Type': 'application/json' }) },
    ...(body && { body: JSON.stringify(body) }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw Object.assign(new ApiError(response.status, error?.error?.code), { text: error?.error?.message as string | undefined })
  }
  return response.status === 204 ? undefined as T : response.json()
}

export const canUpload = () => !!session.get()?.token

export const createVideo = (video: { title: string; category: string; description: string; size_bytes: number }) =>
  request<Upload>('/studio/videos', video)

// S3에 파일을 올린다. fetch는 올린 양을 알려 주지 않아서 XMLHttpRequest를 쓴다.
export function sendFile(upload: Upload, file: File, onProgress: (percent: number) => void) {
  return new Promise<void>((resolve, reject) => {
    const form = new FormData()
    for (const [name, value] of Object.entries(upload.fields)) form.append(name, value)
    form.append('file', file) // file은 fields 뒤에 넣어야 S3가 받는다
    const xhr = new XMLHttpRequest()
    xhr.open('POST', upload.url)
    xhr.upload.onprogress = (event) => { if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100)) }
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new ApiError(xhr.status, 'upload_failed')))
    xhr.onerror = () => reject(new TypeError('network'))
    xhr.send(form)
  })
}

const mine = async (path: string, body: object, method?: 'PATCH'): Promise<MyVideo> => ({ ...await request<Omit<MyVideo, 'live'>>(path, body, method), live: null })
const videoPath = (id: string) => `/studio/videos/${encodeURIComponent(id)}`
export const markUploaded = (id: string) => request<StudioVideo>(`${videoPath(id)}/uploaded`, {})
export const fetchMine = (id: string) => request<StudioVideo>(videoPath(id))
// 내가 올린 영상 전부. 최근에 올린 것부터 온다
export async function fetchAllMine() {
  const videos: MyVideo[] = []
  for (let page: number | null = 1; page;) {
    const { items, next_page }: { items: Omit<MyVideo, 'live'>[]; next_page: number | null } = await request(`/studio/videos?size=100&page=${page}`)
    videos.push(...items.map((video) => ({ ...video, live: null })))
    page = next_page
  }
  return videos
}
// 세부 정보를 고친다. 보낸 것만 바뀐다
export const changeVideo = (id: string, changes: { title?: string; category?: string; description?: string }) =>
  mine(videoPath(id), changes, 'PATCH')
export const publishVideo = (id: string) => mine(`${videoPath(id)}/publish`, {})
// 올린 영상과 다시보기를 지운다. 되돌릴 수 없다. 파일이 많으면 오래 걸린다. 404는 이미 지워진 것이다(다른 창에서 지웠거나, 답이 늦어 다시 눌렀다)
export const deleteVideo = (id: string) => request<void>(videoPath(id), undefined, 'DELETE', 60_000)
  .catch((error) => { if (!(error instanceof ApiError && error.status === 404)) throw error })

export function deleteErrorText(error: unknown) {
  if (!(error instanceof ApiError)) return '지웠는지 확인하지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.'
  if (error.status === 401) return '로그인이 끝났습니다. 다시 로그인한 뒤 지워 주세요.'
  return (error as ApiError & { text?: string }).text ?? '영상을 지우지 못했습니다. 잠시 뒤에 다시 시도해 주세요.' // 변환 중(409), 한꺼번에 많이 지움(503)은 서버가 까닭을 알려 준다
}

// 서버가 알려 준 까닭을 화면 말로 바꾼다
export function uploadErrorText(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401) return '로그인이 끝났습니다. 다시 로그인한 뒤 올려 주세요.'
    if (error.status === 403) return '체험 계정으로는 영상을 올릴 수 없습니다. 카카오·네이버·Google로 로그인해 주세요.'
    if (error.status === 413 || error.code === 'upload_failed') return '파일을 올리지 못했습니다. 2GB가 넘지 않는지 확인하고 다시 시도해 주세요.'
    if (error.status === 429) return '영상은 하루에 5개까지 올릴 수 있습니다. 내일 다시 올려 주세요.'
    if (error.status === 503) return '지금은 영상을 올릴 수 없습니다. 잠시 뒤에 다시 시도해 주세요.'
    return (error as ApiError & { text?: string }).text ?? '잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요.'
  }
  return '인터넷 연결을 확인하고 다시 시도해 주세요.'
}
