type TrackStatus = 'queued' | 'processing' | 'done' | 'failed' | null

// 영상 1개의 정보. 필드 이름은 docs/interfaces/video-metadata.md(I1)를 따르고, 화면이 쓰는 것만 적었다.
export type Video = {
  video_id: string
  title: string
  description: string
  channel: { id?: number; name: string; picture_url?: string | null; youtube_subscribers?: number | null } // 예시 영상에는 name만, 라이브에는 id와 name만 있다
  category: string
  tags?: string[] // 검색에 쓰는 말. 예시 영상의 일부와 라이브에는 없다
  series_title?: string | null
  duration_ms: number
  view_count: number
  like_count: number | null // 목록에는 없어서 null이다. 시청 화면이 따로 받는다(data/community.ts)
  published_at: string
  tracks: { description: TrackStatus; captions: TrackStatus }
  thumbnail_url: string | null
  playback_url: string | null // 예시 영상은 null이다
  license_url: string | null
  credit: string | null // 수집한 영상의 출처 한 줄. 화면에 꼭 보여 준다
  reviewed_at?: string | null // 올린 사람이 해설과 자막을 확인하고 공개한 때. 확인하지 않았으면 null
  origin?: 'upload' | 'collected' // 올린 영상인지 모아 온 영상인지. 예시 영상과 라이브에는 없다
  has_audio?: boolean | null
  can_make_captions?: boolean // 자막이 없을 때 만들어 달라고 할 수 있는지. 서버가 정한다
  live: { viewers: number } | null // I1에 없는 값. 라이브 형식이 정해지면 맞춘다
}

export const hasDescription = (video: Video) => video.tracks.description === 'done'
export const hasCaptions = (video: Video) => video.tracks.captions === 'done'
// 채널 이름에 / ? # 같은 글자가 들어 있을 수 있다
export const channelPath = (name: string) => `/channel/${encodeURIComponent(name)}`
export const pathOf = (video: Video) => (video.live ? `/live/${video.video_id}` : `/watch/${video.video_id}`)
// 다른 곳에 붙여 넣을 주소. seconds를 주면 그 시각부터 재생한다(WatchPage의 ?t=초)
export const addressOf = (path: string, seconds?: number) => `${window.location.href.split('#')[0]}#${path}${seconds === undefined ? '' : `?t=${seconds}`}`
