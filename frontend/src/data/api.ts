import type { Cue } from '../features/sound/types'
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

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API}/api/v1${path}`, { signal: AbortSignal.timeout(15_000) })
  if (!response.ok) throw new ApiError(response.status)
  return response.json()
}

// 서버의 영상에는 live가 없다. 라이브 API가 정해지면 그때 맞춘다.
type ApiVideo = Omit<Video, 'live'>
const toVideo = (video: ApiVideo): Video => ({ ...video, live: null })

export const fetchVideo = async (id: string) => toVideo(await get<ApiVideo>(`/videos/${encodeURIComponent(id)}`))

export const fetchCaptions = (id: string) => get<{ cues: Cue[]; credit: string }>(`/videos/${encodeURIComponent(id)}/captions`)

export async function fetchVideoPage(page: number) {
  const { items, next_page } = await get<{ items: ApiVideo[]; next_page: number | null }>(`/videos?page=${page}&size=100`)
  return { videos: items.map(toVideo), more: next_page !== null }
}
