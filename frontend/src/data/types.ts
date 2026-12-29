type TrackStatus = 'queued' | 'processing' | 'done' | 'failed' | null

// 영상 1개의 정보. 필드 이름은 docs/interfaces/video-metadata.md(I1)를 따르고, 화면이 쓰는 것만 적었다.
export type Video = {
  video_id: string
  title: string
  description: string
  channel: { name: string }
  category: string
  duration_ms: number
  view_count: number
  like_count: number | null // I1은 평가 API에 맡긴 값. 서버가 주기 전까지 null이고, 그때는 수 없이 "좋아요"만 보인다
  published_at: string
  tracks: { description: TrackStatus; captions: TrackStatus }
  thumbnail_url: string | null
  playback_url: string | null // 예시 영상은 null이다
  license_url: string | null
  credit: string | null // 수집한 영상의 출처 한 줄. 화면에 꼭 보여 준다
  live: { viewers: number } | null // I1에 없는 값. 라이브 형식이 정해지면 맞춘다
}

export const hasDescription = (video: Video) => video.tracks.description === 'done'
export const hasCaptions = (video: Video) => video.tracks.captions === 'done'
// 채널 이름에 / ? # 같은 글자가 들어 있을 수 있다
export const channelPath = (name: string) => `/channel/${encodeURIComponent(name)}`
export const pathOf = (video: Video) => (video.live ? `/live/${video.video_id}` : `/watch/${video.video_id}`)
// 다른 곳에 붙여 넣을 주소. seconds를 주면 그 시각부터 재생한다(WatchPage의 ?t=초)
export const addressOf = (path: string, seconds?: number) => `${window.location.href.split('#')[0]}#${path}${seconds === undefined ? '' : `?t=${seconds}`}`
