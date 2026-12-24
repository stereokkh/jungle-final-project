// 영상 1개의 정보. 필드 이름은 docs/interfaces/video-metadata.md(I1)를 따르고, 화면이 쓰는 것만 적었다.
export type Video = {
  video_id: string
  title: string
  channel: { name: string }
  category: string
  duration_ms: number
  view_count: number
  published_at: string
  tracks: { description: 'done' | null; captions: 'done' | null }
  live: { viewers: number; scene: string | null } | null // I1에 없는 값. 라이브 형식이 정해지면 맞춘다
}

export const hasDescription = (video: Video) => video.tracks.description === 'done'
export const hasCaptions = (video: Video) => video.tracks.captions === 'done'
export const pathOf = (video: Video) => (video.live ? `/live/${video.video_id}` : `/watch/${video.video_id}`)
