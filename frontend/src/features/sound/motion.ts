import type { Cue, Effect } from './types'

// 효과음 단어의 움직임. 영상 시각만으로 모양을 정해서, 멈추거나 건너뛰어도 같은 시각이면 같은 모양이다.
// 흔들림은 초당 2번, 0.5초를 넘지 않는다(I3).

type Frames = number[][] // [초, 값, 값, ...]
const HIT: Frames = [[0, -0.6, 0.9, 1.2], [0.22, 0, 1.35, 0.55], [0.35, 0, 0.95, 1.1], [0.5, 0, 1, 1]] // 높이, 가로, 세로
const DROP: Frames = [
  [0, 0.3, 0.3, 0, 1], [0.2, 1.8, 1.8, -4, 1], [0.34, 1.2, 1.2, 0, 1], [0.5, 1.2, 1.2, 0, 1], [0.88, 1, 1.35, 5, 1],
  [0.95, 1.45, 0.6, 2, 1], [1.08, 0.95, 1.1, 0, 1], [1.24, 1, 1, 0, 1], [2.05, 1, 1, 0, 1], [2.45, 1, 1, 0, 0],
] // 가로, 세로, 기울기, 진하기
const RING: Frames = [[0, 24, 0.35, 0], [0.18, -4, 1.12, 1], [0.3, 0, 1, 1], [1.95, 0, 1, 1], [2.35, -8, 0.65, 0]] // 높이(px), 크기, 진하기

// 끝날 때 말이 사라지는 움직임: [움직이는 초, 읽을 시간까지 넣은 초]
const LEAVE: Partial<Record<Effect, [number, number]>> = { scream: [0.72, 1.5], shatter: [1.2, 1.7] }
// 화면에서 튀어나온 글자가 떠 있는 초. 줄이 먼저 끝나도 다 보여 준다
const FLYING: Partial<Record<Effect, number>> = {
  slam: 2.45, hit: 2.45, ring: 2.35, scream: 1.5,
  laugh: 2.35, clap: 2.35, cheer: 2.35, whistle: 2.35, sad: 2.35,
}

// 부서질 때의 조각: 자르는 모양, 날아가는 방향(도), 거리(px), 도는 각도
export const SHARDS: [string, number, number, number][] = [
  ['polygon(0% 0%,36% 0%,46% 54%,0% 42%)', -148, 76, -24], ['polygon(36% 0%,74% 0%,56% 46%,46% 54%)', -86, 64, 16],
  ['polygon(74% 0%,100% 0%,100% 52%,56% 46%)', -28, 78, 26], ['polygon(56% 46%,100% 52%,100% 100%,66% 100%)', 32, 76, 22],
  ['polygon(46% 54%,56% 46%,66% 100%,28% 100%)', 92, 66, -15], ['polygon(0% 42%,46% 54%,28% 100%,0% 100%)', 148, 78, -25],
]

const part = (value: number) => Math.max(0, Math.min(1, value))
const ease = (value: number) => part(value) ** 2 * (3 - 2 * part(value))
function between(frames: Frames, time: number) {
  const next = frames.findIndex((frame) => frame[0] > time)
  if (next === 0) return frames[0].slice(1)
  if (next < 0) return frames[frames.length - 1].slice(1)
  const [from, to] = [frames[next - 1], frames[next]]
  const share = ease((time - from[0]) / (to[0] - from[0]))
  return from.slice(1).map((value, index) => value + (to[index + 1] - value) * share)
}
const swing = (time: number) => (time > 0 && time < 0.5 ? Math.sin(4 * Math.PI * time) : 0)
// 울리는 글자는 옆 글자와 반대로 흔든다. 차례로 늦게 흔들면 모두 합쳐 0.5초를 넘는다
const ringing = (time: number, index: number) => (index % 2 ? -1 : 1) * swing(time)

export type Move = { effect: Effect; at: number; tokens: string[] }

// 줄에서 움직일 단어. 단어와 글이 서로 맞지 않으면 움직이지 않고 글만 보여 준다.
export function moveOf(cue: Cue): Move | null {
  const at = cue.words?.findIndex((word) => word.effect) ?? -1
  if (at < 0) return null
  const tokens = cue.text.split(' ')
  if (tokens.length !== cue.words!.length) return null
  const effect = cue.words![at].effect!
  // 줄이 짧아 사라지는 움직임을 다 보여 줄 수 없으면 제자리에서 움직인다
  const short = !flyMsOf(cue) && cue.endMs - cue.startMs < (LEAVE[effect]?.[1] ?? 0) * 1000
  return { effect: short ? 'hit' : effect, at, tokens }
}

// 화면 속 물건에서 튀어나오는 글자가 떠 있는 구간(ms). 튀어나오지 않는 줄은 null이다.
export function flySpanOf(cue: Cue): { startMs: number; endMs: number } | null {
  const word = cue.words?.find((item) => item.effect && item.fly)
  const stay = word ? (FLYING[word.effect!] ?? 0) * 1000 : 0
  if (!word?.fly || !stay) return null
  const startMs = word.fly.startMs ?? cue.startMs
  const endMs = word.fly.lastMs ? Math.min(startMs + stay, word.fly.lastMs) : startMs + stay
  return endMs > startMs ? { startMs, endMs } : null
}

// 화면 속 물건에서 튀어나오는 글자가 떠 있는 시간(ms). 튀어나오지 않는 줄은 0이다.
export function flyMsOf(cue: Cue) {
  const span = flySpanOf(cue)
  return span ? span.endMs - span.startMs : 0
}

// 박수 순간에 가장 크도록 조금 먼저 커지기 시작해, 다음 박까지 부드럽게 돌아온다
const BEAT = { size: 0.2, rise: 70, fall: 330 } // 커지는 정도(1.2배), 커지는 시간과 돌아오는 시간(ms)
export function beatScale(beats: number[], now: number) {
  let most = 0
  for (const beat of beats) {
    const past = now - beat
    if (past > -BEAT.rise && past < BEAT.fall) most = Math.max(most, past < 0 ? ease(1 + past / BEAT.rise) : 1 - ease(past / BEAT.fall))
  }
  return 1 + most * BEAT.size
}

// 줄 안의 단어를 now(ms)의 모양으로 그린다
export function paintWord(line: HTMLElement, cue: Cue, effect: Effect, now: number) {
  const time = (now - cue.startMs) / 1000
  const letters = [...line.querySelectorAll<HTMLElement>('.moving-letter')]
  letters.forEach((letter, index) => {
    let [x, y, wide, tall, turn] = [0, 0, 1, 1, 0]
    if (effect === 'fear') x = letters.length > 1 ? ease(time / 1.6) * index * 0.16 : swing(time) * 0.07
    if (effect === 'far') tall = 1 - ((ease((time - index * 0.25) / 0.7) * (index + 1)) / Math.max(letters.length, 3)) * 0.39
    if (effect === 'sad') {
      const drop = ease(time - index * 0.2) - ease((time - 1.6) / 0.8)
      y = drop * (Math.min(index, 3) + 1) * 0.05
      turn = drop * 4
    }
    if (effect === 'hit' || effect === 'slam') [y, wide, tall] = between(HIT, time)
    if (effect === 'ring') {
      y = -ringing(time, index) * 0.12
      turn = ringing(time, index) * 6
    }
    if (effect === 'laugh') {
      const hop = time - index * 0.08
      if (hop > 0 && hop < 0.36) y = -Math.sin((Math.PI * hop) / 0.36) * 0.22
    }
    if (effect === 'clap' && time > 0 && time < 0.48) {
      const beat = Math.abs(Math.sin(2 * Math.PI * (time / 0.48)))
      wide = 1 + beat * 0.18
      tall = 1 - beat * 0.1
    }
    if (effect === 'cheer' && time > 0 && time < 0.8) {
      const swell = Math.sin((Math.PI * time) / 0.8) * 0.2
      wide = 1 + swell
      tall = 1 + swell
      y = -swell * 0.4
    }
    if (effect === 'whistle') {
      const wave = time - index * 0.09
      if (wave > 0 && wave < 0.5) y = -Math.sin((Math.PI * wave) / 0.5) * 0.2
    }
    if (effect === 'breath' && time > 0 && time < 1.6) {
      const spread = Math.sin((Math.PI * time) / 1.6)
      x = (index - (letters.length - 1) / 2) * spread * 0.12
    }
    letter.style.transform = `translate(${x}em,${y}em) rotate(${turn}deg) scale(${wide},${tall})`
  })

  const leave = LEAVE[effect]
  if (!leave || flyMsOf(cue)) return
  const left = Math.max(0, now / 1000 - (cue.endMs / 1000 - leave[0])) / leave[0]
  if (effect === 'scream') {
    const go = part((left - 0.36) / 0.61)
    line.querySelector<HTMLElement>('.moving-word')!.style.transform =
      `translateX(${go * go * 26}em) skewX(${-go * 24}deg) scale(${1 + go * 0.62},${1 - go * 0.2})`
    return
  }
  const go = part((left - 0.5) / 0.5)
  const far = 1 - (1 - go) ** 2.4
  line.querySelector<HTMLElement>('.whole')!.style.visibility = go > 0 ? 'hidden' : ''
  line.style.background = go > 0 ? `rgb(0 0 0 / ${1 - go})` : '' // 빈 상자만 남지 않게 조각과 함께 흐려진다
  line.querySelectorAll<HTMLElement>('.shard').forEach((shard, index) => {
    const [, angle, distance, turn] = SHARDS[index]
    const way = (angle * Math.PI) / 180
    shard.style.visibility = go > 0 ? 'visible' : 'hidden'
    shard.style.opacity = String((1 - go) ** 1.6)
    shard.style.filter = `blur(${go * 2.6}px)`
    shard.style.transform = `translate(${Math.cos(way) * distance * far}px,${Math.sin(way) * distance * 0.72 * far + 10 * go * go}px) rotate(${turn * far}deg) scale(${1 - far * 0.36})`
  })
}

// 물건의 움직임 경로(path)가 있으면 elapsed(ms)에 맞춰 자리를 보간한다
function spotAt(fly: NonNullable<NonNullable<Cue['words']>[number]['fly']>, elapsedMs: number): [number, number] {
  const points = fly.path
  if (!points?.length) return [fly.x, fly.y]
  const next = points.findIndex((point) => point[0] > elapsedMs)
  if (next === 0) return [points[0][1], points[0][2]]
  if (next < 0) return [points.at(-1)![1], points.at(-1)![2]]
  const [from, to] = [points[next - 1], points[next]]
  const share = ease((elapsedMs - from[0]) / (to[0] - from[0]))
  return [from[1] + (to[1] - from[1]) * share, from[2] + (to[2] - from[2]) * share]
}

// 물건에서 튀어나온 글자를 now(ms)의 모양으로 그린다. box는 영상 그림이 놓인 자리다.
export function paintFly(node: HTMLElement, cue: Cue, now: number, box: DOMRect) {
  const { effect, fly } = cue.words!.find((word) => word.fly)!
  const elapsedMs = now - (fly!.startMs ?? cue.startMs)
  const time = elapsedMs / 1000
  const [rawX, rawY] = spotAt(fly!, elapsedMs)
  const half = Math.min(0.5, (node.offsetWidth * 0.9) / box.width)
  const clampX = (val: number) => Math.max(half, Math.min(1 - half, val))
  const x = clampX(rawX) // 끝에 있는 물건이면 글자가 잘리지 않을 만큼 안으로 들인다
  const put = (left: number, top: number, opacity: number, transform: string) => {
    node.style.left = `${box.left + left * box.width}px`
    node.style.top = `${box.top + top * box.height}px`
    node.style.opacity = String(opacity)
    node.style.transform = `translate(-50%,-50%) ${transform}`
  }
  if (effect === 'slam' || effect === 'hit') {
    // 튀어나와 0.5초부터 바닥(또는 fly.to)까지 점점 빠르게 떨어지고 한 번 작게 튄다
    const [wide, tall, turn, opacity] = between(DROP, time)
    const floor = fly!.to ? fly!.to.y : 1 - (node.offsetHeight / 2 + 4) / box.height
    const landX = fly!.to ? clampX(fly!.to.x) : x
    const fall = part((time - 0.5) / 0.42) ** 2
    const hop = time > 0.92 && time < 1.2 ? Math.sin((Math.PI * (time - 0.92)) / 0.28) * 0.05 : 0
    put(x + (landX - x) * fall, rawY + Math.max(0, floor - rawY) * fall - hop, opacity, `rotate(${turn}deg) scale(${wide},${tall})`)
  } else if (effect === 'scream') {
    // 0.78초는 읽게 두고, 먼 쪽 끝으로 날아가 화면을 나간다
    const go = part((Math.max(0, time - 0.78) / 0.72 - 0.36) / 0.61)
    const way = x > 0.5 ? -1 : 1
    const size = Math.min(1, 0.5 + time * 4)
    put(x + way * go * go * 1.2, rawY - go * go * 0.05, 1, `skewX(${-way * go * 24}deg) scale(${size * (1 + go * 0.62)},${size * (1 - go * 0.2)})`)
  } else {
    const [up, size, opacity] = between(RING, time)
    put(x, Math.max(0.14, rawY - 0.16) + up / box.height, opacity, `scale(${size})`)
    node.querySelectorAll<HTMLElement>('.moving-letter').forEach((letter, index) => {
      const wave = effect === 'ring' ? ringing(time, index) : 0
      letter.style.transform = wave ? `translateY(${-wave * 0.13}em) rotate(${wave * 6}deg)` : ''
    })
  }
}
