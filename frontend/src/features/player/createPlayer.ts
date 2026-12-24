import type { Attach, Media, Player, PlayerEvents, PlayerState } from './types'

const DUCKED = 0.3 // 해설이 나오는 동안의 영상 소리. 정할 것(건호)
const clamp = (value: number, max: number) => Math.max(0, Math.min(max, value))

export type OwnedPlayer = Player & { destroy: () => void }

// I8의 player를 만든다. 영상은 처음 재생하거나 이동할 때 받는다(I5: 목록만 볼 때는 영상을 받지 않는다).
export function createPlayer(media: Media, attach: Attach): OwnedPlayer {
  const listeners: { [K in keyof PlayerEvents]: Set<(detail: PlayerEvents[K]) => void> } = {
    play: new Set(), pause: new Set(), seek: new Set(), timeupdate: new Set(), ended: new Set(), change: new Set(),
  }
  let attached: Promise<void> | null = null
  let detach: (() => void) | null = null
  let turn = 0 // 떼거나 새로 붙일 때마다 는다. 그 전에 시작한 일의 결과는 버린다
  let wanted = false // 시청자가 재생을 원하는지. 영상이 준비되기 전에 누른 것도 기억한다
  let ready = false // media에 영상이 붙었는지
  let targetMs: number | null = null // 영상 길이를 알기 전에 이동한 곳
  let volume = 1
  let ducked = false
  let state: PlayerState = {
    paused: true, waiting: false, failed: false, currentMs: 0, durationMs: 0,
    volume, muted: media.muted, rate: media.playbackRate, captionsOn: false, descriptionOn: false,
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
    turn++
    detach?.()
    detach = null
    attached = null
    ready = false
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
    const mine = ++turn
    update({ failed: false, waiting: true })
    attached = attach(() => { if (mine === turn) fail() }).then(
      (off) => {
        if (mine !== turn) return off()
        detach = off
        ready = true
      },
      () => { if (mine === turn) fail() },
    )
    return attached
  }

  async function play() {
    wanted = true
    const loading = prepare()
    update()
    if (!ready) await loading
    if (!ready || !wanted) return false
    try {
      await media.play()
      return true
    } catch {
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
  function applyVolume() {
    media.volume = volume * (ducked ? DUCKED : 1)
    update()
  }
  function setVolume(next: number) {
    volume = clamp(next, 1)
    media.muted = false
    applyVolume()
  }

  const now = () => ({ currentMs: getCurrentMs() })
  const handlers: Record<string, () => void> = {
    loadedmetadata() {
      if (targetMs !== null) {
        media.currentTime = targetMs / 1000
        targetMs = null
      }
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
    setDescription: (on) => update({ descriptionOn: on }),
    setCaptions: (on) => update({ captionsOn: on }),
    duck(on) { ducked = on; applyVolume() },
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
