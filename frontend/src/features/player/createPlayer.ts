import type { Attach, Media, Player, PlayerEvents, PlayerState } from './types'

const clamp = (value: number, max: number) => Math.max(0, Math.min(max, value))

export type OwnedPlayer = Player & { replace: (attach: Attach) => void; destroy: () => void }

// I8의 player를 만든다. 영상은 처음 재생하거나 이동할 때 받는다(I5: 목록만 볼 때는 영상을 받지 않는다).
export function createPlayer(media: Media, attach: Attach): OwnedPlayer {
  const listeners: { [K in keyof PlayerEvents]: Set<(detail: PlayerEvents[K]) => void> } = {
    play: new Set(), pause: new Set(), seek: new Set(), timeupdate: new Set(), ended: new Set(), change: new Set(),
  }
  let attached: Promise<void> | null = null
  let attachment = new AbortController() // 취소하면 붙인 영상을 뗀다
  let wanted = false // 시청자가 재생을 원하는지. 영상이 준비되기 전에 누른 것도 기억한다
  let stale = false // 멈춘 동안 다른 영상으로 바뀌었는지. 다시 재생할 때 새로 붙인다
  let ready = false // media에 영상이 붙었는지
  let targetMs: number | null = null // 영상 길이를 알기 전에 이동한 곳
  let leftSec: number | null = null // 끝난 방송을 다른 주소로 바꿀 때 남아 있던 길이
  let volume = 1
  let chooseQuality: (height: number | null) => void = () => {}
  let state: PlayerState = {
    paused: true, waiting: false, failed: false, currentMs: 0, durationMs: 0,
    volume, muted: media.muted, rate: media.playbackRate, qualities: [], quality: null, captionsOn: false, descriptionOn: false,
  }

  const getCurrentMs = () => targetMs ?? Math.round(media.currentTime * 1000)

  function emit<K extends keyof PlayerEvents>(name: K, detail: PlayerEvents[K]) {
    for (const listener of [...listeners[name]]) listener(detail)
  }
  // 바뀐 것이 있을 때만 새 상태를 만들어 알린다
  function update(changes: Partial<PlayerState> = {}) {
    const next: PlayerState = {
      ...state,
      paused: ready ? media.paused : !wanted,
      currentMs: getCurrentMs(),
      durationMs: Number.isFinite(media.duration) ? Math.round(media.duration * 1000) : 0,
      volume,
      muted: media.muted,
      rate: media.playbackRate,
      ...changes,
    }
    const names = Object.keys(next) as (keyof PlayerState)[]
    if (names.every((name) => next[name] === state[name])) return
    state = next
    emit('change', state)
  }

  function release() {
    ready = false // 떼면서 media가 보내는 이벤트를 넘기도록 먼저 바꾼다
    attached = null
    stale = false
    attachment.abort()
  }
  // 끝난 방송은 새로 붙이면 처음부터 나온다. 두 주소는 끝나는 때가 같으므로 남은 길이로 자리를 찾는다. 방송 중에는 길이가 무한이다.
  function swap() {
    leftSec = Number.isFinite(media.duration) ? media.duration - media.currentTime : null
    release()
  }
  function fail() {
    const { currentMs } = state
    release()
    wanted = false
    targetMs = currentMs || null // 다시 시도하면 보던 곳부터 이어진다
    update({ failed: true, waiting: false })
  }
  function prepare() {
    if (attached) return attached
    attachment = new AbortController()
    const { signal } = attachment
    const failOnce = () => { if (!signal.aborted) fail() }
    update({ failed: false, waiting: true })
    attached = attach(signal, failOnce, (qualities, choose) => {
      if (signal.aborted) return
      chooseQuality = choose
      if (state.quality !== null) choose(state.quality)
      update({ qualities })
    }).then(() => {
      if (signal.aborted) return
      ready = true
      if (media.readyState > 0) handlers.loadedmetadata() // 영상 정보가 먼저 와 있으면 기다리던 곳으로 바로 옮긴다
    }, failOnce)
    return attached
  }

  async function play() {
    wanted = true
    if (stale) swap()
    const loading = prepare()
    update()
    if (!ready) await loading
    if (!ready || !wanted) return false
    const { signal } = attachment
    try {
      await media.play()
      return true
    } catch {
      if (signal.aborted) return false // 기다리는 사이에 다른 영상으로 바뀌었다
      // 브라우저가 막았거나, 시작하기 전에 멈췄다
      wanted = !media.paused
      update({ waiting: false })
      return false
    }
  }
  function pause() {
    wanted = false
    if (ready) media.pause()
    update(ready ? {} : { waiting: false })
  }
  function seekTo(ms: number) {
    const to = clamp(Math.round(ms), state.durationMs || Infinity)
    if (ready && media.readyState > 0) {
      media.currentTime = to / 1000
    } else {
      targetMs = to
      void prepare()
    }
    update()
  }
  function setVolume(next: number) {
    volume = clamp(next, 1)
    media.volume = volume
    media.muted = false
    update()
  }

  const now = () => ({ currentMs: getCurrentMs() })
  const handlers: Record<string, () => void> = {
    loadedmetadata() {
      if (targetMs !== null) {
        media.currentTime = targetMs / 1000
        targetMs = null
      } else if (leftSec !== null && Number.isFinite(media.duration)) media.currentTime = Math.max(0, media.duration - leftSec)
      leftSec = null
      update()
    },
    play() { wanted = true; update(); emit('play', now()) },
    pause() { wanted = false; update(); emit('pause', now()) },
    seeked() { update(); emit('seek', now()) },
    timeupdate() { update(); emit('timeupdate', now()) },
    ended() { update({ waiting: false }); emit('ended', now()) },
    waiting() { update({ waiting: true }) },
    playing() { update({ waiting: false }) },
    canplay() { update({ waiting: false }) },
    durationchange() { update() },
    volumechange() { update() },
    ratechange() { update() },
  }
  // 영상을 떼거나 새로 붙이는 동안 media가 보내는 이벤트는 시청자가 한 일이 아니므로 넘긴다
  for (const [name, handler] of Object.entries(handlers)) {
    handlers[name] = () => { if (ready || name === 'volumechange' || name === 'ratechange') handler() }
    media.addEventListener(name, handlers[name])
  }

  update() // 예시 영상처럼 처음부터 길이를 아는 것도 있다

  return {
    on(name, listener) {
      listeners[name].add(listener)
      return () => { listeners[name].delete(listener) }
    },
    getState: () => state,
    getCurrentMs,
    play,
    pause,
    toggle: () => (state.paused ? void play() : pause()),
    seekTo,
    seekBy: (ms) => seekTo(getCurrentMs() + ms),
    setVolume,
    changeVolume: (amount) => setVolume(volume + amount),
    setMuted(muted) { media.muted = muted; update() },
    setRate(rate) { media.playbackRate = rate; update() },
    setQuality(quality) { chooseQuality(quality); update({ quality }) },
    setDescription: (on) => update({ descriptionOn: on }),
    setCaptions: (on) => update({ captionsOn: on }),
    // 같은 방송의 다른 주소로 바꾼다. 재생 중이면 바로 이어 가고, 멈춰 있으면 보던 화면을 그대로 둔다.
    replace(next) {
      attach = next
      if (!attached) return
      if (!wanted) { stale = true; return }
      swap()
      void play()
    },
    // 화면을 떠날 때 영상을 떼어 더 받지 않게 한다. 다시 play()를 부르면 새로 붙는다.
    destroy() {
      wanted = false
      if (ready) media.pause()
      release()
      targetMs = null
      update({ waiting: false })
    },
  }
}
