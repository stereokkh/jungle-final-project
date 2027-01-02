import { ApiError, failureText, request, type ApiLive } from './api'

// 방송하기 API(docs/interfaces/live-studio.md). 내 채널의 방송 설정을 읽고 바꾼다.
export type Box = [left: number, top: number, right: number, bottom: number] // 화면을 1로 본 비율
export type Place = { name: string; box: Box }
export type Change = Place & { percent: number }
// 탐지 영역(ROI). AI가 해설을 만들 때 화면에서 살필 곳
export type Detection = { ocr: Place[]; pixel: Change[]; object: Box | null }
export type Broadcast = {
  title: string
  description: string
  category: string
  save_replay: boolean
  detection: Detection | null
  server_url: string
  stream_key: string
  state: 'off' | 'preparing' | 'on'
  live: ApiLive | null
}
type Changes = Partial<Pick<Broadcast, 'title' | 'description' | 'category' | 'save_replay' | 'detection'>>

const PATH = '/studio/live'
export const fetchBroadcast = (token: string) => request<Broadcast>(PATH, { token })
export const changeBroadcast = (token: string, changes: Changes) => request<Broadcast>(PATH, { token, body: changes, method: 'PATCH' })
export const makeNewKey = (token: string) => request<Broadcast>(`${PATH}/key`, { token, method: 'POST' })

// 서버의 분류(backend/src/modules/upload/router.py의 Category)
export const CATEGORIES = ['드라마', '다큐', '뉴스', '교육', '예능', '스포츠', '연예', '기타', '요리', '게임', '음악', '여행', '연예·일상', '나레이션', '버튜버']

export const saveFailure = (error: unknown) =>
  error instanceof ApiError && error.status === 422 ? '저장할 수 없는 값이 있습니다. 적은 내용을 확인해 주세요.' : failureText(error)
