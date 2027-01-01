import type { Cue } from '../features/sound/types'
import type { Vote } from './mine'
import type { Video } from './types'

// 서버 주소. 배포할 때는 빈 값을 넣어(infra/deploy.sh) 화면과 같은 주소로 요청한다.
// 내 컴퓨터의 서버를 쓰려면 VITE_API_URL=http://localhost:8000 npm run dev 로 실행한다.
const API: string | undefined = import.meta.env.VITE_API_URL
// 주소를 정하지 않으면 서버 없이 예시 영상으로 화면만 볼 수 있다
export const USE_SAMPLE = API === undefined

export class ApiError extends Error {
  // code는 서버가 적어 준 까닭. 예) blocked_word. reason은 화면에 그대로 보여 주는 말(지금은 계정 정지 사유뿐)
  constructor(readonly status: number, readonly code?: string, readonly reason?: string) {
    super(`API가 ${status}로 답했다`)
  }
}

// 요청이 실패했을 때 보여 줄 말(docs/ux-messages.md 3.1). 무엇이 안 됐는지는 쓰는 화면이 앞에 붙인다.
export function failureText(error: unknown) {
  if (!(error instanceof ApiError)) return '인터넷 연결을 확인하고 다시 시도해 주세요.'
  if (error.code === 'suspended') return `이용이 정지된 계정입니다.\n${error.reason ? `정지 사유: ${error.reason}.\n` : ''}운영자에게 문의해 주세요.` // 로그인할 때만 온다(docs/interfaces/admin.md)
  return error.status === 403 ? '이 작업을 할 권한이 없습니다.' : '잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요.'
}

type Options = { token?: string; body?: object; keepalive?: boolean; method?: 'POST' | 'PUT' | 'PATCH' | 'DELETE' }

export async function request<T>(path: string, { token, body, keepalive, method }: Options = {}): Promise<T> {
  const response = await fetch(`${API}/api/v1${path}`, {
    signal: AbortSignal.timeout(15_000),
    method: method ?? (body && 'POST'),
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body && { 'Content-Type': 'application/json' }) },
    ...(body && { body: JSON.stringify(body), keepalive }),
  })
  if (!response.ok) {
    const error = (await response.json().catch(() => null))?.error
    throw new ApiError(response.status, error?.code, error?.reason)
  }
  return response.status === 204 ? undefined as T : response.json()
}

// 서버의 영상에는 live와 like_count가 없다. 정해지면 그때 맞춘다.
type ApiVideo = Omit<Video, 'live' | 'like_count'> & { like_count?: number | null }
const toVideo = (video: ApiVideo): Video => ({ ...video, like_count: video.like_count ?? null, live: null })
type Page<T> = { items: T[]; next_page: number | null }

// 내 채널(docs/interfaces/upload.md). 채널 이름은 겹칠 수 있어서 내가 올린 영상에서 찾는다. 올린 영상이 없으면 채널도 없다(null).
export const fetchMyChannel = async (token: string) => (await request<Page<ApiVideo>>('/studio/videos?size=1', { token })).items.at(0)?.channel ?? null

export const fetchVideo = async (id: string) => toVideo(await request<ApiVideo>(`/videos/${encodeURIComponent(id)}`))

// 영상 신고(docs/interfaces/admin.md). 까닭은 서버가 받는 글과 같아야 한다. 라이브, 댓글, 채널을 신고하는 주소는 아직 없다.
export const REPORT_REASONS = ['자막이 나오지 않음', '해설이 화면과 다름', '저작권 침해', '번쩍이는 장면', '부적절한 내용', '기타']
export const reportVideo = (token: string, id: string, reason: string, detail: string) => request<void>(`/videos/${encodeURIComponent(id)}/reports`, { token, body: { reason, detail } })

// polishing은 먼저 나온 자막을 보여 주면서 서버가 아직 다듬는 중이라는 뜻이다. 다듬은 자막이 오면 version이 오른다.
export const fetchCaptions = (id: string) => request<{ cues: Cue[]; credit: string; version: number; polishing: boolean }>(`/videos/${encodeURIComponent(id)}/captions`)

// 자막을 만들어 달라고 한다(I4). 이미 있거나 만드는 중이면 그 상태를 돌려준다.
// ahead는 먼저 만들 영상 수, minutes는 자막이 나올 때까지 남은 시간의 어림이다. 언제 될지 모르면 null이다.
export type CaptionJob = { status: Video['tracks']['captions']; ahead: number | null; minutes: number | null }
export const askCaptions = (id: string) => request<CaptionJob>(`/videos/${encodeURIComponent(id)}/caption-jobs`, { method: 'POST' })
export const fetchCaptionJob = (id: string) => request<CaptionJob>(`/videos/${encodeURIComponent(id)}/caption-jobs`)

export async function fetchVideoPage(page: number) {
  const { items, next_page } = await request<Page<ApiVideo>>(`/videos?page=${page}&size=100`)
  return { videos: items.map(toVideo), more: next_page !== null }
}

// 검색(I6). 뜻이 가까운 영상을 잘 맞는 순서로 최대 20개 준다.
export const fetchSearch = async (query: string) => (await request<Page<ApiVideo>>(`/search?${new URLSearchParams({ q: query })}`)).items.map(toVideo)

// 라이브(docs/interfaces/live-chat.md). 화면은 라이브도 영상 1개로 다룬다. 라이브 자막은 useLiveCaptions가 따로 받고, 해설이 있는지는 화면이 확인한다(useLiveDescription).
export type ApiLive = Pick<Video, 'title' | 'description' | 'channel' | 'category' | 'playback_url' | 'thumbnail_url'> & { live_id: string; started_at: string; viewer_count: number }
const liveToVideo = ({ live_id, started_at, viewer_count, title, description, channel, category, playback_url, thumbnail_url }: ApiLive): Video => ({
  video_id: live_id, title, description, channel, category, playback_url, thumbnail_url,
  duration_ms: 0, view_count: 0, like_count: null, published_at: started_at,
  tracks: { description: null, captions: null }, license_url: null, credit: null,
  live: { viewers: viewer_count },
})
const livePath = (id: string) => `/lives/${encodeURIComponent(id)}`
export const fetchLives = async () => (await request<{ items: ApiLive[] }>('/lives')).items.map(liveToVideo)
export const fetchLive = async (id: string) => liveToVideo(await request<ApiLive>(livePath(id)))

export type ApiChat = { id: number; name: string; text: string; amount?: number | null; created_at: string } // amount는 후원일 때만 있다
export const sendChat = (token: string | undefined, liveId: string, text: string) => request<ApiChat>(`${livePath(liveId)}/chats`, { token, body: { text } })
// 시연용 후원(#127). 실제 결제는 없다. 서버는 같은 후원을 가리지 않으므로 저절로 다시 보내지 않는다.
export const sendDonation = (token: string | undefined, liveId: string, amount: number, text: string) =>
  request<ApiChat>(`${livePath(liveId)}/donations`, { token, body: { amount, text } })
// 채팅은 WebSocket으로 받기만 한다. API가 빈 값이면 화면과 같은 주소다.
export const openChat = (liveId: string) => new WebSocket(`${(API || location.origin).replace(/^http/, 'ws')}/api/v1${livePath(liveId)}/chat`)

// 아이디로 가입하고 로그인한다(docs/interfaces/login.md). 가입하면 바로 로그인된다.
type LoggedIn = { token: string; expires_at: string; user: { account: string; name: string } }
export type SignUpInput = { account: string; password: string; name: string; agreed: string[] }
export const signUp = (input: SignUpInput) => request<LoggedIn>('/signup', { body: input })
export const logIn = (account: string, password: string) => request<LoggedIn>('/login', { body: { account, password } })

// 시청 기록(I6). 최근에 본 순서다.
type ApiHistory = { video: { video_id: string }; position_ms: number; watched_at: string }
export const fetchHistory = async (token: string) => (await request<Page<ApiHistory>>('/history?size=100', { token })).items

// 보던 자리를 저장한다. 탭을 닫는 중에도 끝까지 보내도록 keepalive를 켠다.
export const savePosition = (token: string, video_id: string, position_ms: number) =>
  request('/history', { token, body: { video_id, position_ms }, keepalive: true })

// 시청 기록 지우기(docs/interfaces/login.md). 영상을 주면 그것 하나, 안 주면 전부 지운다.
export const deleteHistory = (token: string, video_id?: string) =>
  request(video_id ? `/history/${encodeURIComponent(video_id)}` : '/history', { token, method: 'DELETE' })

// 조회수·좋아요·구독·댓글(docs/interfaces/community.md). 토큰을 보내면 내가 누른 것도 알려 준다.
export type ApiReactions = { like_count: number; my_vote: Vote | null; subscriber_count: number; subscribed: boolean }
export type ApiReply = { id: number; name: string; text: string; like_count: number; my_vote: Vote | null; mine: boolean; created_at: string; edited_at: string | null }
export type ApiComment = ApiReply & { replies: ApiReply[] }
const videoPath = (id: string) => `/videos/${encodeURIComponent(id)}`
export const addView = (id: string, viewer_id: string) => request<{ view_count: number }>(`${videoPath(id)}/views`, { body: { viewer_id } })
export const fetchReactions = (token: string | undefined, id: string) => request<ApiReactions>(`${videoPath(id)}/reactions`, { token })
export const putVote = (token: string | undefined, id: string, vote: Vote | null) => request<ApiReactions>(`${videoPath(id)}/vote`, { token, body: { vote }, method: 'PUT' })
export const fetchSubscription = (token: string | undefined, channelId: number) =>
  request<{ subscribed: boolean; subscriber_count: number }>(`/channels/${channelId}/subscription`, { token })
export const putSubscription = (token: string, channelId: number, on: boolean) =>
  request(`/channels/${channelId}/subscription`, { token, method: on ? 'PUT' : 'DELETE' })
export async function fetchSubscriptions(token: string) {
  const channels: { id: number; name: string }[] = []
  for (let page: number | null = 1; page !== null;) {
    const got: Page<{ id: number; name: string }> = await request(`/subscriptions?page=${page}&size=100`, { token })
    channels.push(...got.items)
    page = got.next_page
  }
  return channels
}
export const fetchComments = (token: string | undefined, id: string, sort: string, page: number) =>
  request<Page<ApiComment> & { total: number }>(`${videoPath(id)}/comments?sort=${sort}&page=${page}&size=50`, { token })
export const postComment = (token: string | undefined, id: string, text: string, parent?: string) =>
  request<ApiReply>(`${videoPath(id)}/comments`, { token, body: { text, parent_id: parent ? Number(parent) : null } })
export const editComment = (token: string | undefined, id: string, text: string) => request<ApiReply>(`/comments/${id}`, { token, body: { text }, method: 'PATCH' })
export const deleteComment = (token: string | undefined, id: string) => request(`/comments/${id}`, { token, method: 'DELETE' })
export const putCommentVote = (token: string | undefined, id: string, vote: Vote | null) => request<ApiReply>(`/comments/${id}/vote`, { token, body: { vote }, method: 'PUT' })

// 회사 로그인(docs/interfaces/login.md). 회사 화면으로 가야 해서 fetch가 아니라 주소를 옮긴다.
export type Company = 'kakao' | 'naver' | 'google'
export const fetchCompanies = async () => (await request<{ companies: Company[] }>('/login')).companies
export const companyLoginUrl = (company: Company) => `${API}/api/v1/login/${company}`
// 회사에서 돌아온 뒤 토큰을 받는다. 처음 온 사람은 409로 답하므로 약관 동의를 받아 다시 부른다.
export const finishLogin = (agreed: string[]) =>
  request<LoggedIn>('/login/finish', { body: { agreed } })
export const logOut = (token: string) => request('/logout', { token, method: 'POST' })
export const leaveService = (token: string) => request('/me', { token, method: 'DELETE' })
