import { ApiError, fetchVideo } from './api'
import type { Video } from './types'

// 동영상 편집기에서 고치는 나레이션. 끝난 방송의 다시보기와 그 방송에 나간 해설이다(docs/interfaces/streaming.md의 ad.json).
// 고친 해설을 받는 API가 아직 없어서 고친 것은 이 브라우저에만 저장한다.

// start와 length는 초. 직접 더한 해설은 original이 없다
export type Line = { id: string; start: number; length: number; text: string; state: 'new' | 'ok' | 'off'; original?: { start: number; length: number; text: string } }
type Said = { n: number; offset: number; duration: number; text: string } // n: 해설이 시작하는 방송 조각의 번호, offset: 그 조각 안의 초

export const MOST = 50 // ad.json에는 최근 50줄만 남는다
export const LONGEST = 200 // 해설 한 줄의 글자 수

// 다시보기의 번호는 방송 번호로 만든다(backend/src/modules/live/replay.py)
export const replayId = (liveId: string) => liveId.replace(/^l/, 'v')
export const liveIdOf = (videoId: string) => videoId.replace(/^v/, 'l')

// 다시보기. 아직 만들지 않았으면 null
export const fetchReplay = (videoId: string): Promise<Video | null> =>
  fetchVideo(videoId).catch((error) => {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  })

// 조각마다 시작하는 초. 올리지 못해 빠진 조각도 길이는 센다(플레이어와 같다)
export function pieceStarts(playlist: string) {
  const starts = new Map<number, number>()
  let at = 0
  for (const [, seconds, number] of playlist.matchAll(/#EXTINF:([\d.]+),[^\n]*\n(?:#[^\n]*\n)*(\d+)\.ts/g)) {
    starts.set(Number(number), at)
    at += Number(seconds)
  }
  return starts
}

// 방송에 나간 해설을 다시보기의 시각으로 바꾼다. 해설이 없던 방송은 빈 목록이다(CDN은 없는 파일에 403으로 답한다)
export async function fetchSaid(liveId: string, playbackUrl: string): Promise<Line[]> {
  const get = (url: string) => fetch(url, { signal: AbortSignal.timeout(15_000) })
  const said = await get(playbackUrl.replace(/hls\/[^/]+\/index\.m3u8.*$/, `hls/live/${encodeURIComponent(liveId)}/ad.json`))
  if (said.status === 403 || said.status === 404) return []
  const playlist = await get(playbackUrl)
  if (!said.ok || !playlist.ok) throw new ApiError(said.ok ? playlist.status : said.status)
  const lines = await said.json().then(({ lines }: { lines?: Said[] }) => lines, () => null)
  if (!Array.isArray(lines)) throw new ApiError(500)
  const starts = pieceStarts(await playlist.text())
  if (lines.length && !starts.size) throw new ApiError(500) // 재생목록이 깨졌다. 나레이션이 없던 것으로 보이면 안 된다
  const seen = new Map<string, number>() // 같은 자리에 둘이 있으면 뒤의 것에 번호를 붙인다
  return lines.filter(({ n }) => starts.has(n)).map(({ n, offset, duration, text }) => {
    const original = { start: Math.round((starts.get(n)! + offset) * 10) / 10, length: duration, text }
    const id = `${n}-${offset}`
    const same = seen.get(id) ?? 0
    seen.set(id, same + 1)
    return { id: same ? `${id}-${same}` : id, state: 'new' as const, ...original, original }
  })
}

const keyOf = (liveId: string) => `audivia.live-lines.${liveId}`

// 고쳐 둔 것을 방송에 나간 해설 위에 덮는다. 처음 해설은 늘 서버의 것을 쓴다
export function withEdits(liveId: string, lines: Line[]): Line[] {
  try {
    const saved = (JSON.parse(localStorage.getItem(keyOf(liveId)) ?? '[]') as Line[]).filter((line) => Number.isFinite(line?.start) && Number.isFinite(line.length) && typeof line.text === 'string')
    const edited = new Map(saved.map((line) => [line.id, line]))
    return byTime([...lines.map((line) => ({ ...line, ...edited.get(line.id), original: line.original })), ...saved.filter((line) => !line.original)])
  } catch {
    return lines
  }
}

// 처음과 다르거나 직접 더한 해설인지
export const isEdited = ({ text, start, original }: Line) => text !== original?.text || start !== original.start

// 저장했으면 true
export function saveEdits(liveId: string, lines: Line[]) {
  try {
    localStorage.setItem(keyOf(liveId), JSON.stringify(lines.filter((line) => line.state !== 'new' || isEdited(line))))
    return true
  } catch {
    return false
  }
}

export const byTime = (lines: Line[]) => [...lines].sort((a, b) => a.start - b.start)
