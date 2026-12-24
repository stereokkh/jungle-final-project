import { SCRIPT_RANGE } from '../../data/sample'
import type { Media } from './types'

// 서버 없이 화면을 볼 때 쓰는 가짜 영상. 그림과 소리 없이 시간만 흐른다.
// 예시 대본이 있는 곳에서 시작하고, 대본이 끝나면 그 처음으로 되돌아간다.
export class SampleMedia extends EventTarget implements Media {
  readonly duration: number
  readonly readyState = 4
  volume = 1
  muted = false
  playbackRate = 1
  private at: number // 멈춘 곳(초)
  private since: number | null = null // 흐르기 시작한 때
  private timer: ReturnType<typeof setInterval> | undefined

  constructor(durationMs: number) {
    super()
    this.duration = durationMs / 1000
    this.at = durationMs > SCRIPT_RANGE.toMs ? 288 : 0
  }

  get paused() {
    return this.since === null
  }
  get currentTime() {
    return Math.min(this.duration, this.since === null ? this.at : this.at + (performance.now() - this.since) / 1000)
  }
  set currentTime(seconds: number) {
    this.at = seconds
    if (this.since !== null) this.since = performance.now()
    this.send('seeked')
    this.send('timeupdate')
  }

  async play() {
    if (this.since !== null) return
    if (this.at >= this.duration) this.at = 0
    this.since = performance.now()
    this.timer = setInterval(() => this.tick(), 250)
    this.send('play')
    this.send('playing')
  }
  pause() {
    if (this.since === null) return
    this.at = this.currentTime
    this.since = null
    clearInterval(this.timer)
    this.send('pause')
  }

  private tick() {
    const before = this.at * 1000 < SCRIPT_RANGE.toMs
    if (before && this.duration * 1000 > SCRIPT_RANGE.toMs && this.currentTime * 1000 >= SCRIPT_RANGE.toMs) {
      this.currentTime = SCRIPT_RANGE.fromMs / 1000
    }
    this.send('timeupdate')
    if (this.currentTime >= this.duration) {
      this.pause()
      this.send('ended')
    }
  }
  private send(name: string) {
    this.dispatchEvent(new Event(name))
  }
}
