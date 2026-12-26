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
const FLYING: Partial<Record<Effect, number>> = { slam: 2.45, ring: 2.35, scream: 1.5 }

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

// 화면 속 물건에서 튀어나오는 글자가 떠 있는 시간(ms). 튀어나오지 않는 줄은 0이다.
export function flyMsOf(cue: Cue) {
  const word = cue.words?.find((item) => item.effect)
  return word?.fly ? (FLYING[word.effect!] ?? 0) * 1000 : 0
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

// 물건에서 튀어나온 글자를 now(ms)의 모양으로 그린다. box는 영상 그림이 놓인 자리다.
export function paintFly(node: HTMLElement, cue: Cue, now: number, box: DOMRect) {
  const time = (now - cue.startMs) / 1000
  const { effect, fly } = cue.words!.find((word) => word.fly)!
  const half = Math.min(0.5, (node.offsetWidth * 0.9) / box.width)
  const x = Math.max(half, Math.min(1 - half, fly!.x)) // 끝에 있는 물건이면 글자가 잘리지 않을 만큼 안으로 들인다
  const put = (left: number, top: number, opacity: number, transform: string) => {
    node.style.left = `${box.left + left * box.width}px`
    node.style.top = `${box.top + top * box.height}px`
    node.style.opacity = String(opacity)
    node.style.transform = `translate(-50%,-50%) ${transform}`
  }
  if (effect === 'slam') {
    // 튀어나와 0.5초부터 영상 맨 아래까지 점점 빠르게 떨어지고 한 번 작게 튄다
    const [wide, tall, turn, opacity] = between(DROP, time)
    const floor = 1 - (node.offsetHeight / 2 + 4) / box.height
    const fall = part((time - 0.5) / 0.42) ** 2
    const hop = time > 0.92 && time < 1.2 ? Math.sin((Math.PI * (time - 0.92)) / 0.28) * 0.05 : 0
    put(x, fly!.y + Math.max(0, floor - fly!.y) * fall - hop, opacity, `rotate(${turn}deg) scale(${wide},${tall})`)
  } else if (effect === 'ring') {
    const [up, size, opacity] = between(RING, time)
    put(x, Math.max(0.14, fly!.y - 0.16) + up / box.height, opacity, `scale(${size})`)
    node.querySelectorAll<HTMLElement>('.moving-letter').forEach((letter, index) => {
      const wave = ringing(time, index)
      letter.style.transform = `translateY(${-wave * 0.13}em) rotate(${wave * 6}deg)`
    })
  } else {
    // 0.78초는 읽게 두고, 먼 쪽 끝으로 날아가 화면을 나간다
    const go = part((Math.max(0, time - 0.78) / 0.72 - 0.36) / 0.61)
    const way = x > 0.5 ? -1 : 1
    const size = Math.min(1, 0.5 + time * 4)
    put(x + way * go * go * 1.2, fly!.y - go * go * 0.05, 1, `skewX(${-way * go * 24}deg) scale(${size * (1 + go * 0.62)},${size * (1 - go * 0.2)})`)
  }
}
