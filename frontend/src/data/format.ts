import { hasDescription, type Video } from './types'

// 288 -> "4:48", 4300 -> "1:11:40"
export function clock(seconds: number): string {
  const two = (value: number) => String(value).padStart(2, '0')
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return `${hours > 0 ? `${hours}:${two(minutes)}` : minutes}:${two(seconds % 60)}`
}

// 288 -> "4분 48초", 4300 -> "1시간 11분 40초". 스크린 리더와 음성에는 이쪽을 쓴다
export function spokenTime(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return `${hours > 0 ? `${hours}시간 ` : ''}${hours > 0 || minutes > 0 ? `${minutes}분 ` : ''}${seconds % 60}초`
}

const compact = new Intl.NumberFormat('ko-KR', { notation: 'compact' }) // 1.2만, 33만, 1197만

export function ago(iso: string): string {
  const hours = Math.floor((Date.now() - Date.parse(iso)) / 3_600_000)
  const days = Math.floor(hours / 24)
  if (hours < 1) return '방금'
  if (days < 1) return `${hours}시간 전`
  if (days < 7) return `${days}일 전`
  if (days < 30) return `${Math.floor(days / 7)}주 전`
  if (days < 365) return `${Math.floor(days / 30)}개월 전`
  return `${Math.floor(days / 365)}년 전`
}

export const isNew = (video: Video) => Date.now() - Date.parse(video.published_at) < 8 * 86_400_000

// 이름마다 늘 같은 색을 고른다(0~359)
export const hueOf = (name: string) => [...name].reduce((sum, letter) => (sum * 31 + letter.codePointAt(0)!) % 360, 7)

export const lengthOf = (video: Video) => clock(Math.round(video.duration_ms / 1000))
export const countOf = (count: number) => compact.format(count)
export const viewsOf = (video: Video) =>
  video.live
    ? `${video.live.viewers.toLocaleString('ko-KR')}명 시청 중`
    : `조회수 ${compact.format(video.view_count)}회 · ${ago(video.published_at)}`
// 시청 화면의 설명 첫 줄
export const headingOf = (video: Video) => (video.live ? `현재 ${viewsOf(video)}` : viewsOf(video)).replace(' · ', '  ')

// 번호 카드에 보이는 한 줄
export const summaryOf = (video: Video) =>
  `${video.channel.name} · ${video.live ? '지금 라이브' : `${Math.floor(video.duration_ms / 60_000)}분`}`

// 문장 부호로 끝나는 제목이나 채팅 뒤에 부호가 겹치지 않게 한다: '쉽습니다., ' -> '쉽습니다. '
export function tidy(text: string): string {
  return text.replace(/([.!?])[.,]/g, '$1')
}

// 시각 지원에서 카드 하나를 읽는 문장. 고르는 데 덜 중요한 조회수와 올린 때는 맨 끝에 읽는다.
export function sentenceOf(video: Video): string {
  if (video.live) return tidy(`${video.title}, ${video.channel.name}, 지금 라이브. ${viewsOf(video)}.`)
  // 해설이 완성됐을 때만 읽는다. 모든 영상의 상태를 말하면 들을 것이 길어진다
  return tidy(`${video.title}, ${video.channel.name}, ${spokenTime(Math.round(video.duration_ms / 1000))}${hasDescription(video) ? ', 해설 완성' : ''}. ${viewsOf(video).replace(' · ', ', ')}.`)
}

// '집밥연구소' -> '집밥연구소를', '소리공방' -> '소리공방을'
export function withObjectParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1) - 0xac00
  return word + (code >= 0 && code % 28 > 0 ? '을' : '를')
}
