import type { Video } from './types'

// 288 -> "04:48", 4300 -> "1:11:40"
export function clock(seconds: number): string {
  const two = (value: number) => String(value).padStart(2, '0')
  const hours = Math.floor(seconds / 3600)
  return `${hours > 0 ? `${hours}:` : ''}${two(Math.floor(seconds / 60) % 60)}:${two(seconds % 60)}`
}

// 288 -> "4분 48초", 4300 -> "1시간 11분 40초". 스크린 리더와 음성에는 이쪽을 쓴다
export function spokenTime(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  return `${hours > 0 ? `${hours}시간 ` : ''}${Math.floor(seconds / 60) % 60}분 ${seconds % 60}초`
}

const compact = new Intl.NumberFormat('ko-KR', { notation: 'compact', maximumFractionDigits: 1 })

function ago(iso: string): string {
  const days = Math.floor((Date.now() - Date.parse(iso)) / 86_400_000)
  if (days < 1) return '오늘'
  if (days < 7) return `${days}일 전`
  if (days < 30) return `${Math.floor(days / 7)}주 전`
  if (days < 365) return `${Math.floor(days / 30)}개월 전`
  return `${Math.floor(days / 365)}년 전`
}

export const isNew = (video: Video) => Date.now() - Date.parse(video.published_at) < 8 * 86_400_000

// 이름마다 늘 같은 색을 고른다(0~359)
export const hueOf = (name: string) => [...name].reduce((sum, letter) => (sum * 31 + letter.codePointAt(0)!) % 360, 7)

export const lengthOf = (video: Video) => clock(Math.round(video.duration_ms / 1000))
export const viewsOf = (video: Video) =>
  video.live
    ? `${video.live.viewers.toLocaleString('ko-KR')}명 시청 중`
    : `조회수 ${compact.format(video.view_count)}회 · ${ago(video.published_at)}`

// 번호 카드에 보이는 한 줄
export const summaryOf = (video: Video) =>
  `${video.channel.name} · ${video.live ? '지금 라이브' : `${Math.floor(video.duration_ms / 60_000)}분`}`

// 시각 지원에서 카드 하나를 읽는 한 문장
export function sentenceOf(video: Video): string {
  const length = video.live ? '지금 라이브' : spokenTime(Math.round(video.duration_ms / 1000))
  return `${video.title}, ${video.channel.name}, ${length}.`
}

// '집밥연구소' -> '집밥연구소를', '소리공방' -> '소리공방을'
export function withObjectParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00
  return word + (code >= 0 && code % 28 > 0 ? '을' : '를')
}
