import { hasCaptions, hasDescription, type Video } from './types'

// 288 -> "04:48"
export function clock(seconds: number): string {
  const two = (value: number) => String(value).padStart(2, '0')
  return `${two(Math.floor(seconds / 60))}:${two(seconds % 60)}`
}

// 288 -> "4분 48초". 스크린 리더와 음성에는 이쪽을 쓴다
export const spokenTime = (seconds: number) => `${Math.floor(seconds / 60)}분 ${seconds % 60}초`

const compact = new Intl.NumberFormat('ko-KR', { notation: 'compact', maximumFractionDigits: 1 })

function ago(iso: string): string {
  const days = Math.floor((Date.now() - Date.parse(iso)) / 86_400_000)
  if (days < 1) return '오늘'
  if (days < 7) return `${days}일 전`
  if (days < 30) return `${Math.floor(days / 7)}주 전`
  if (days < 365) return `${Math.floor(days / 30)}개월 전`
  return `${Math.floor(days / 365)}년 전`
}

export const lengthOf = (video: Video) => clock(Math.round(video.duration_ms / 1000))
export const viewsOf = (video: Video) =>
  video.live
    ? `${video.live.viewers.toLocaleString('ko-KR')}명 시청 중`
    : `조회수 ${compact.format(video.view_count)}회 · ${ago(video.published_at)}`

const supportOf = (video: Video) => (hasDescription(video) ? '해설 있음' : hasCaptions(video) ? '자막만 있음' : '해설 없음')

// 번호 카드에 보이는 한 줄
export function summaryOf(video: Video): string {
  const length = video.live ? '지금 라이브' : `${Math.floor(video.duration_ms / 60_000)}분`
  return `${video.channel.name} · ${length} · ${supportOf(video)}`
}

// 시각 지원에서 카드 하나를 읽는 한 문장
export function sentenceOf(video: Video): string {
  const length = video.live ? '지금 라이브' : spokenTime(Math.round(video.duration_ms / 1000))
  return `${video.title}, ${video.channel.name}, ${length}, ${supportOf(video)}.`
}

// '집밥연구소' -> '집밥연구소를', '소리공방' -> '소리공방을'
export function withObjectParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00
  return word + (code >= 0 && code % 28 > 0 ? '을' : '를')
}
