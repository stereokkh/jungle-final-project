// 플레이어 약속(I8, docs/interfaces/player.md). 시간은 ms, 음량은 0~1이다.
// 영상을 다루는 기능은 <video>를 직접 만지지 않고 모두 이것을 쓴다.

export interface PlayerState {
  paused: boolean
  waiting: boolean
  failed: boolean
  currentMs: number
  durationMs: number // 아직 모르면 0
  volume: number
  muted: boolean
  rate: number
  qualities: number[] // 고를 수 있는 화질(세로 크기). 하나뿐이거나 모르면 비어 있다
  quality: number | null // 고른 화질. null이면 자동
  captionsOn: boolean
  descriptionOn: boolean // 정할 것(건호)
}

export interface PlayerEvents {
  play: { currentMs: number }
  pause: { currentMs: number }
  seek: { currentMs: number }
  timeupdate: { currentMs: number }
  ended: { currentMs: number }
  change: PlayerState
}

export interface Player {
  on<K extends keyof PlayerEvents>(name: K, listener: (detail: PlayerEvents[K]) => void): () => void
  getState(): PlayerState
  getCurrentMs(): number

  play(): Promise<boolean>
  pause(): void
  toggle(): void
  seekTo(ms: number): void
  seekBy(ms: number): void
  setVolume(volume: number): void
  changeVolume(amount: number): void
  setMuted(muted: boolean): void
  setRate(rate: number): void
  setQuality(height: number | null): void
  setDescription(on: boolean): void // 정할 것(건호)
  setCaptions(on: boolean): void
}

// createPlayer가 다루는 것. 진짜 영상(<video>)과 예시 영상(SampleMedia)이 모두 이 모양이다.
export type Media = EventTarget &
  Pick<HTMLVideoElement, 'currentTime' | 'duration' | 'paused' | 'readyState' | 'volume' | 'muted' | 'playbackRate' | 'play' | 'pause'>

// 영상 주소를 media에 붙인다. 떼려면 signal을 취소한다. 붙이기 전에 취소되면 media를 건드리지 않는다.
// 화질이 여러 개면 onQualities로 알리고, 고르는 함수를 함께 넘긴다.
export type Attach = (signal: AbortSignal, onError: () => void, onQualities: (heights: number[], choose: (height: number | null) => void) => void) => Promise<void>
