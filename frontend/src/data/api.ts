import type { Video } from './types'

// 서버 주소. 배포할 때는 빈 값을 넣어(infra/deploy.sh) 화면과 같은 주소로 요청한다.
// 내 컴퓨터의 서버를 쓰려면 VITE_API_URL=http://localhost:8000 npm run dev 로 실행한다.
const API: string | undefined = import.meta.env.VITE_API_URL
// 주소를 정하지 않으면 서버 없이 예시 영상으로 화면만 볼 수 있다
export const USE_SAMPLE = API === undefined

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`API가 ${status}로 답했다`)
  }
}

// 요청이 실패했을 때 보여 줄 말(I9)
export const failureText = (error: unknown) =>
  error instanceof ApiError ? '잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요.' : '인터넷 연결을 확인하고 다시 시도해 주세요.'

type Options = { token?: string; body?: object; keepalive?: boolean; method?: 'POST' | 'DELETE' }

async function request<T>(path: string, { token, body, keepalive, method }: Options = {}): Promise<T> {
  const response = await fetch(`${API}/api/v1${path}`, {
    signal: AbortSignal.timeout(15_000),
    method: method ?? (body && 'POST'),
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body && { 'Content-Type': 'application/json' }) },
    ...(body && { body: JSON.stringify(body), keepalive }),
  })
  if (!response.ok) throw new ApiError(response.status)
  return response.status === 204 ? undefined as T : response.json()
}

// 서버의 영상에는 live와 like_count가 없다. 정해지면 그때 맞춘다.
type ApiVideo = Omit<Video, 'live' | 'like_count'> & { like_count?: number | null }
const toVideo = (video: ApiVideo): Video => ({ ...video, like_count: video.like_count ?? null, live: null })
type Page<T> = { items: T[]; next_page: number | null }

export const fetchVideo = async (id: string) => toVideo(await request<ApiVideo>(`/videos/${encodeURIComponent(id)}`))

export async function fetchVideoPage(page: number) {
  const { items, next_page } = await request<Page<ApiVideo>>(`/videos?page=${page}&size=100`)
  return { videos: items.map(toVideo), more: next_page !== null }
}

// 검색(I6). 뜻이 가까운 영상을 잘 맞는 순서로 최대 20개 준다.
export const fetchSearch = async (query: string) => (await request<Page<ApiVideo>>(`/search?${new URLSearchParams({ q: query })}`)).items.map(toVideo)

// 로그인(I6). 비밀번호가 없는 체험 계정으로 들어간다.
export const logIn = (account: string) => request<{ token: string; expires_at: string; user: { account: string; name: string } }>('/login', { body: { account } })

// 시청 기록(I6). 최근에 본 순서다.
type ApiHistory = { video: { video_id: string }; position_ms: number; watched_at: string }
export const fetchHistory = async (token: string) => (await request<Page<ApiHistory>>('/history?size=100', { token })).items

// 보던 자리를 저장한다. 탭을 닫는 중에도 끝까지 보내도록 keepalive를 켠다.
export const savePosition = (token: string, video_id: string, position_ms: number) =>
  request('/history', { token, body: { video_id, position_ms }, keepalive: true })

// 시청 기록 지우기(docs/interfaces/login.md). 영상을 주면 그것 하나, 안 주면 전부 지운다.
export const deleteHistory = (token: string, video_id?: string) =>
  request(video_id ? `/history/${encodeURIComponent(video_id)}` : '/history', { token, method: 'DELETE' })

// 회사 로그인(docs/interfaces/login.md). 회사 화면으로 가야 해서 fetch가 아니라 주소를 옮긴다.
export type Company = 'kakao' | 'naver' | 'google'
export const fetchCompanies = async () => (await request<{ companies: Company[] }>('/login')).companies
export const companyLoginUrl = (company: Company) => `${API}/api/v1/login/${company}`
// 회사에서 돌아온 뒤 토큰을 받는다. 처음 온 사람은 409로 답하므로 약관 동의를 받아 다시 부른다.
export const finishLogin = (agreed: string[]) =>
  request<{ token: string; expires_at: string; user: { account: string; name: string } }>('/login/finish', { body: { agreed } })
// 이메일 회원가입과 로그인(#248). 서버 API는 아직 없다. 요청 모양은 #248에 적은 초안이고, 서버가 정해지면 맞춘다.
// 답은 회사 로그인과 같은 모양(token, expires_at, user)이다. 이미 있는 이메일이면 409, 이메일이나 비밀번호가 틀리면 401.
type LoggedIn = { token: string; expires_at: string; user: { account: string; name: string } }
export type SignUpInput = { email: string; password: string; nickname: string; agreed: string[] }
export const signUp = (input: SignUpInput) => request<LoggedIn>('/signup', { body: input })
export const logInWithEmail = (email: string, password: string) => request<LoggedIn>('/login/email', { body: { email, password } })
export const logOut = (token: string) => request('/logout', { token, method: 'POST' })
export const leaveService = (token: string) => request('/me', { token, method: 'DELETE' })
