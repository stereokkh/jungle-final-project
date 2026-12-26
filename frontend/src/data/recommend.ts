import type { Video } from './types'

// 홈의 분류와 영상 순서. 지금은 본 영상의 주제를 세기만 한다.
// 추천 알고리즘이 생기면 이 파일의 함수를 서버가 준 결과로 바꾸면 되고, 화면은 고치지 않아도 된다.

// 많이 본 주제부터. 예) ['요리', '여행', '교육']
export function topicsOf(watched: Video[]): string[] {
  const counts = new Map<string, number>()
  for (const { category } of watched) counts.set(category, (counts.get(category) ?? 0) + 1)
  return [...counts.keys()].toSorted((a, b) => counts.get(b)! - counts.get(a)!)
}

// 많이 본 주제가 앞에 더 자주 나오되 한 주제만 이어지지 않게 섞고, 이미 본 영상은 뒤로 보낸다
export function feedOf(videos: Video[], watched: Video[]): Video[] {
  const topics = topicsOf(watched)
  const watchedIds = new Set(watched.map((video) => video.video_id))
  const seen = new Map<string, number>()
  const scored = videos.map((video) => {
    const nth = seen.get(video.category) ?? 0
    seen.set(video.category, nth + 1)
    const found = topics.indexOf(video.category)
    const rank = found < 0 ? topics.length : found
    return { video, score: nth * (rank + 1) + rank / 10 + (watchedIds.has(video.video_id) ? 1_000_000 : 0) }
  })
  return scored.toSorted((a, b) => a.score - b.score).map(({ video }) => video)
}

// 지금 보는 영상 다음에 볼 것. 같은 주제의 영상을 목록 순서대로 돌고, 그 뒤에 다른 주제를 놓는다.
export function nextOf(videos: Video[], current: Video): { next: Video[]; previous: Video | undefined } {
  const vods = videos.filter((video) => !video.live)
  const same = vods.filter((video) => video.category === current.category)
  const at = same.findIndex((video) => video.video_id === current.video_id)
  const around = at < 0 ? same : [...same.slice(at + 1), ...same.slice(0, at)]
  const others = vods.filter((video) => video.category !== current.category)
  return { next: [...around, ...others].slice(0, 8), previous: around.at(-1) }
}
