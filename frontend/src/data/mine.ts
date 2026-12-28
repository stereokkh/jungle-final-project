import { createSavedStore } from '../shared/store'
import { USE_SAMPLE } from './api'
import { CHANNELS, CONTINUE, HISTORY, PLAYLIST, type Comment } from './sample'
import { SAMPLE_SESSION } from './session'

export type ListName = 'subscribed' | 'favorites' | 'saved' | 'hidden' | 'blocked' | 'hiddenNotices' | 'openedNotices' | 'searches'
export type Bell = 'all' | 'custom' | 'none' // 채널마다 고르는 알림: 전체, 맞춤설정, 없음
export type NoticeOption = 'subscriptions' | 'recommended' | 'channel' | 'replies' | 'making' | 'news'
export type Privacy = '공개' | '일부 공개' | '비공개'
export type Playlist = { id: string; name: string; videos: string[]; privacy: Privacy }
export type Vote = 'like' | 'dislike'

// 계정마다 저장하는 것. 시청 기록만 서버(I6)에도 있고, 나머지는 API가 없어서 이 브라우저에만 저장한다.
// API가 생기면 ViewerProvider에서 그 항목을 바꾸는 함수만 서버에 보내도록 고친다.
export type Mine = Record<ListName, string[]> & {
  watchedAt: Record<string, number> // 영상마다 마지막으로 본 때
  positions: Record<string, number> // 영상마다 마지막으로 보던 곳(ms)
  forgotten: Record<string, number> // 시청 기록에서 지운 때. 서버에 지우는 API가 없어서, 이보다 먼저 본 기록은 숨긴다
  clearedAt: number // 시청 기록을 모두 지운 때
  historyOn: boolean // 끄면 시청 기록을 남기지 않는다
  notice: 'new' | 'read' // 예시 알림의 상태
  bells: Record<string, Bell>
  noticeOptions: Record<NoticeOption, boolean>
  playlists: Playlist[]
  votes: Record<string, Vote> // 영상과 댓글의 좋아요, 싫어요
  comments: Record<string, Comment[]> // 영상마다의 댓글
}

const EMPTY: Mine = {
  subscribed: [], favorites: [], saved: [], hidden: [], blocked: [], hiddenNotices: [], openedNotices: [], searches: [],
  watchedAt: {}, positions: {}, forgotten: {}, clearedAt: 0, historyOn: true,
  notice: 'read', bells: {},
  noticeOptions: { subscriptions: true, recommended: true, channel: true, replies: true, making: true, news: false },
  playlists: [], votes: {}, comments: {},
}

const DAY = 86_400_000
const HISTORY_DAYS = [0, 0, 1, 1, 2, 3, 5, 9] // 예시 기록을 본 날(며칠 전)

const sample = (): Mine => ({
  ...EMPTY,
  subscribed: CHANNELS.map((channel) => channel.name),
  favorites: ['집밥연구소', '소리공방'],
  saved: ['v3'],
  watchedAt: Object.fromEntries(HISTORY.map(({ video_id }, index) => [video_id, Date.now() - (HISTORY_DAYS[index] ?? 9) * DAY - index])),
  positions: Object.fromEntries(CONTINUE.map(({ video, watched }) => [video.video_id, Math.round(video.duration_ms * watched)])),
  notice: 'new',
  bells: { 집밥연구소: 'all' },
  playlists: [{ id: 'p1', name: '자주 듣는 음악', privacy: '비공개', videos: PLAYLIST.map((video) => video.video_id) }],
})

const stores = new Map<string, ReturnType<typeof createSavedStore<Mine>>>()

// 계정 하나의 저장한 것. 로그인하지 않았으면 검색어만 쓴다.
export function mineOf(account = 'guest') {
  const store = stores.get(account) ?? createSavedStore(`audivia.mine.${account}`, USE_SAMPLE && account === SAMPLE_SESSION.account ? sample() : EMPTY)
  stores.set(account, store)
  return store
}

// 탈퇴한 계정이 이 브라우저에 남긴 것을 지운다
export function forgetMine(account: string) {
  stores.delete(account)
  try {
    localStorage.removeItem(`audivia.mine.${account}`)
  } catch {
    // 저장한 것이 없다
  }
}
