import type { Video } from './types'

export type Chapter = { at: number; title: string } // at은 초
export const TIME = /(?:(\d{1,2}):)?(\d{1,2}):([0-5]\d)(?!\d)/
export const secondsOf = (time: string) => time.split(':').reduce((sum, part) => sum * 60 + Number(part), 0)

// 설명에 적힌 시간표로 챕터를 만든다. 규칙은 유튜브와 같다: 0:00에서 시작하고, 세 개 이상, 차례대로, 하나가 10초 이상.
export function chaptersOf(video: Video): Chapter[] {
  const found: Chapter[] = []
  for (const line of video.description.split(/\r?\n/)) {
    const time = line.match(TIME)
    if (!time) continue
    // 시간만 감쌌던 따옴표와 괄호도 함께 뺀다. 예) "00:00" 오프닝, 오프닝 (0:00)
    const title = line.replace(time[0], '').replace(/""|“”|‘’|''|\(\)|\[\]/, '').replace(/^[\s\-–—~:|.)\](]+|[\s\-–—~:|(\[]+$/g, '')
    const at = secondsOf(time[0])
    if (title && (found.length > 0 || at === 0)) found.push({ at, title })
  }
  const end = Math.round(video.duration_ms / 1000)
  const right = found.length >= 3 && found.every(({ at }, index) => (found[index + 1]?.at ?? end) - at >= 10)
  return right ? found : []
}
export const chapterAt = (chapters: Chapter[], seconds: number) => chapters.findLast(({ at }) => at <= seconds)
