import type { Cue, Effect, Music } from './types'

// 효과음 단어의 움직임. 영상 시각만으로 모양을 정해서, 멈추거나 건너뛰어도 같은 시각이면 같은 모양이다.
// 이름과 뜻은 docs/interfaces/sound-caption.md(I3)의 "효과음의 움직임"에 있다.

type Frames = number[][] // [초, 값, 값, ...]
const HIT: Frames = [[0, -0.6, 0.9, 1.2], [0.22, 0, 1.35, 0.55], [0.35, 0, 0.95, 1.1], [0.5, 0, 1, 1]] // 높이, 가로, 세로
const DROP: Frames = [
  [0, 0.3, 0.3, 0, 1], [0.2, 1.8, 1.8, -4, 1], [0.34, 1.2, 1.2, 0, 1], [0.5, 1.2, 1.2, 0, 1], [0.88, 1, 1.35, 5, 1],
  [0.95, 1.45, 0.6, 2, 1], [1.08, 0.95, 1.1, 0, 1], [1.24, 1, 1, 0, 1], [2.05, 1, 1, 0, 1], [2.45, 1, 1, 0, 0],
] // 가로, 세로, 기울기, 진하기
const RING: Frames = [[0, 24, 0.35, 0], [0.18, -4, 1.12, 1], [0.3, 0, 1, 1], [1.95, 0, 1, 1], [2.35, -8, 0.65, 0]] // 높이(px), 크기, 진하기

// 깨지는 소리가 끝날 때 쏟아지는 초와, 읽을 시간까지 넣은 초
const SHATTER = { fall: 0.75, least: 1.7 }
// 화면에서 튀어나온 글자가 떠 있는 초. 줄이 먼저 끝나도 다 보여 준다
const FLYING: Partial<Record<Effect, number>> = {
  slam: 2.45, hit: 2.45, thud: 2.45, burst: 2.45, open: 2.45, shut: 2.45,
  ring: 2.35, phone: 2.35, doorbell: 2.35, bell: 2.35, beep: 2.35, honk: 2.35, blow: 2.35, alarm: 2.35,
  scream: 1.5, laugh: 2, clap: 2, cheer: 2, crowd: 2, whistle: 2.4, sad: 2.4, flow: 2.4,
}

// 소리의 느낌을 색으로도 보인다. 비슷한 느낌끼리 같은 색이다. 고대비에서는 쓰지 않는다
export const SOUND_COLOR = '#8fd3ff'
export const TINT: Partial<Record<Effect, string>> = {
  fire: '#d96262', burst: '#d96262', flow: '#6a8ff7', sad: '#6468ea', scream: '#8f80bf',
  laugh: '#ecc95e', clap: '#ecc95e', crowd: '#ecc95e', cheer: '#ecc95e', // 즐거움: 노랑
  honk: '#ec8f45', alarm: '#ec8f45', beep: '#ec8f45', blow: '#ec8f45', // 조심하라는 소리: 주황
  phone: '#6fc28d', doorbell: '#6fc28d', bell: '#6fc28d', ring: '#6fc28d', // 부르는 소리: 초록
  knock: '#b9976c', open: '#b9976c', shut: '#b9976c', rattle: '#b9976c', slam: '#b9976c', thud: '#b9976c', hit: '#b9976c', // 문과 부딪히는 소리: 나무색
  bark: '#eab197', meow: '#eab197', shatter: '#d3e6f5', breath: '#b3bac6', whistle: '#9edbcb',
}

// 부서질 때의 조각: 자르는 모양, 날아가는 방향(도), 거리(px), 도는 각도, 금이 갈 때 어긋나는 거리(em)
export const SHARDS: [string, number, number, number, [number, number]][] = [
  ['polygon(0% 0%,36% 0%,46% 54%,0% 42%)', -148, 76, -24, [-0.07, -0.05]],
  ['polygon(36% 0%,74% 0%,56% 46%,46% 54%)', -86, 64, 16, [0.025, -0.075]],
  ['polygon(74% 0%,100% 0%,100% 52%,56% 46%)', -28, 78, 26, [0.08, -0.045]],
  ['polygon(56% 46%,100% 52%,100% 100%,66% 100%)', 32, 76, 22, [0.075, 0.06]],
  ['polygon(46% 54%,56% 46%,66% 100%,28% 100%)', 92, 66, -15, [-0.02, 0.08]],
  ['polygon(0% 42%,46% 54%,28% 100%,0% 100%)', 148, 78, -25, [-0.075, 0.055]],
]

const { sin, cos, PI } = Math
export const part = (value: number) => Math.max(0, Math.min(1, value))
export const ease = (value: number) => part(value) ** 2 * (3 - 2 * part(value))
export const hump = (value: number) => (value > 0 && value < 1 ? sin(PI * value) : 0)
export const most = (values: number[]) => Math.max(0, ...values)
function between(frames: Frames, time: number) {
  const next = frames.findIndex((frame) => frame[0] > time)
  if (next === 0) return frames[0].slice(1)
  if (next < 0) return frames[frames.length - 1].slice(1)
  const [from, to] = [frames[next - 1], frames[next]]
  const share = ease((time - from[0]) / (to[0] - from[0]))
  return from.slice(1).map((value, index) => value + (to[index + 1] - value) * share)
}
const swing = (time: number) => (time > 0 && time < 0.5 ? sin(4 * PI * time) : 0)

// 움직임의 크기. amp는 사용자가 고른 세기(1 많이, 0.5 조금)이고, "조금"은 많이를 줄인 것이 아니라 떨지 않는 다른 모양이다.
// size는 스타일이 정하는 배수, colored가 거짓이면(고대비) 색으로 보이는 움직임은 하지 않는다
export type Amount = { colored?: boolean; amp?: number; size?: number }

export type Move = { effect: Effect; at: number; tokens: string[] }

// 줄에서 움직일 단어. 단어와 글이 서로 맞지 않으면 움직이지 않고 글만 보여 준다.
export function moveOf(cue: Cue): Move | null {
  const at = cue.words?.findIndex((word) => word.effect) ?? -1
  if (at < 0) return null
  // 함께 움직일 두 낱말("개 짖는")은 떨어지지 않는 빈칸으로 이어져 있다
  const said = cue.words!.map((word) => word.text).join(' ')
  const tokens = cue.text.replace(said.replaceAll('\u00a0', ' '), () => said).split(' ')
  if (tokens.length !== cue.words!.length) return null
  const effect = cue.words![at].effect!
  // 줄이 짧아 부서지는 움직임을 다 보여 줄 수 없으면 제자리에서 움직인다
  const short = effect === 'shatter' && cue.endMs - cue.startMs < SHATTER.least * 1000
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

// 박자 순간에 가장 크도록 조금 먼저 커지기 시작해, 다음 박까지 부드럽게 돌아온다. 0~1
const BEAT = { rise: 70, fall: 330 } // 커지는 시간과 돌아오는 시간(ms)
function pulse(beats: number[], now: number) {
  return most(beats.map((beat) => {
    const past = now - beat
    if (past <= -BEAT.rise || past >= BEAT.fall) return 0
    return past < 0 ? ease(1 + past / BEAT.rise) : 1 - ease(past / BEAT.fall)
  }))
}
// 박자가 있으면 줄 전체가 커졌다 돌아온다. 아래 움직임은 박자를 자기 모양으로 쓰므로 뺀다
const OWN_BEAT = new Set<Effect | undefined>(['knock', 'rattle', 'fire', 'shatter', 'crowd'])
export const beatsOf = (cue: Cue, effect: Effect | undefined) => (OWN_BEAT.has(effect) ? undefined : cue.beats)
export function paintBeats(line: HTMLElement, cue: Cue, effect: Effect | undefined, now: number, { amp = 1, size = 1 }: Amount = {}) {
  const beats = beatsOf(cue, effect)
  if (!beats || (effect === 'clap' && amp < 1)) return // 박수의 "조금"은 글자가 저마다 커진다(poseOf)
  line.querySelector<HTMLElement>('.whole')!.style.transform = `scale(${1 + 0.2 * pulse(beats, now) * (cue.force ?? 1) * size * amp})`
}

type Pose = { x: number; y: number; wide: number; tall: number; turn: number; blur?: number }

// 글자 하나의 모양. 거리는 글자 크기의 배수(em), now는 ms, time은 줄이 시작한 뒤의 초다
function poseOf(effect: Effect, cue: Cue, now: number, time: number, index: number, count: number, amp: number): Pose {
  const big = amp >= 1
  const pose: Pose = { x: 0, y: 0, wide: 1, tall: 1, turn: 0 }
  const side = index - (count - 1) / 2 // 가운데에서 얼마나 떨어진 글자인지
  const grow = (share: number) => { pose.wide += share; pose.tall += share }
  switch (effect) {
    case 'fear':
      pose.x = count > 1 ? ease(time / 1.6) * index * 0.16 : swing(time) * 0.07
      break
    case 'far':
      pose.tall = 1 - ((ease((time - index * 0.25) / 0.7) * (index + 1)) / Math.max(count, 3)) * 0.39
      break
    case 'sad': {
      if (cue.swell) { // 흐느낄 때마다 천천히 처지고 확 돌아온다
        const at = now - index * 80
        const drop = most(cue.swell.map(([from, to, size]) => size * (at < to ? ease((at - from) / (to - from)) : 1 - ease((at - to) / 150))))
        pose.y = drop * 0.24
        pose.turn = drop * 6
        break
      }
      const drop = ease(time - index * 0.2) - ease((time - 1.6) / 0.8)
      pose.y = drop * (Math.min(index, 3) + 1) * 0.05
      pose.turn = drop * 4
      break
    }
    case 'hit':
      [pose.y, pose.wide, pose.tall] = between(HIT, time)
      break
    case 'ring': {
      const wave = swing(time - index * 0.08)
      pose.y = -wave * 0.12
      pose.turn = wave * 6
      break
    }
    case 'phone': { // 1초 떨고 1초 쉰다
      const at = time % 2
      if (!big) { // 떨지 않고 글자가 번갈아 오르내린다. 줄여도 보이도록 세기로 나눠 둔다
        const late = at - index * 0.08
        const wave = late > 0 && late < 1 ? sin(4.8 * PI * late) * ease((1 - late) / 0.15) : 0
        pose.y = (-wave * 0.127) / amp
        pose.turn = (wave * 6.36) / amp
        break
      }
      const shake = at < 1 ? sin(at * 18 * PI) * ease(at / 0.06) * ease((1 - at) / 0.06) : 0
      pose.x = shake * 0.05
      pose.turn = shake * 3
      break
    }
    case 'doorbell': { // 앞 글자는 높이, 뒤 글자는 낮게
      const at = time % 2.2
      const first = index < Math.ceil(count / 2)
      const up = first ? hump(at / 0.45) : hump((at - 0.45) / 0.6)
      pose.y = -up * (first ? 0.4 : 0.2)
      grow(up * 0.15)
      break
    }
    case 'bell': { // 한 번 높이 튀고, 흔들림이 잦아든다
      const up = hump(time / 0.4)
      pose.y = -up * 0.4
      grow(up * 0.15)
      pose.turn = time > 0.4 ? sin((time - 0.4) * 3.2 * PI) * Math.max(0, 1 - (time - 0.4) / 1.8) * 8 : 0
      break
    }
    case 'alarm': // "많이"는 말 전체가 흔들린다(paintWord). "조금"은 천천히 커졌다 작아진다
      if (!big) grow((hump((time % 1.2) / 0.4) + hump(((time % 1.2) - 0.5) / 0.4)) * 0.2)
      break
    case 'beep': {
      const at = time % 1.5
      grow((ease(at / 0.2) - ease((at - 0.8) / 0.2)) * (big ? 0.6 : 0.25))
      break
    }
    case 'meow': { // 운 길이만큼 위로 늘어난다. 짧게 울면 낮게 솟는다
      const up = most(called(cue).map(([from, to]) => {
        const long = Math.max(0.24, (to - from) / 1000)
        return Math.min(1, 0.3 + long * 0.875) * hump(((now - from) / 1000 - index * long * 0.11) / (long * (1 - 0.11 * (count - 1))))
      }))
      pose.y = -up * (big ? 0.22 : 0.28)
      if (!big) break
      pose.tall += up * 0.5
      pose.wide -= up * 0.08
      pose.turn = side * 5 * up
      break
    }
    case 'blow': {
      const at = time % 1.5
      pose.x = side * (big ? 0.105 : 0.07) * (ease(at / 0.12) - ease((at - 0.6) / 0.12))
      break
    }
    case 'laugh': { // "하" 한 번에 한 글자씩 튄다
      if (!cue.swell) {
        const hop = hump((time - index * 0.12) / 0.36)
        pose.y = -hop * 0.28
        pose.tall += hop * 0.1
        break
      }
      // "조금"은 두 글자씩 낮게 튄다
      const mine = (nth: number) => (big ? nth % count === index : nth % Math.ceil(count / 2) === Math.floor(index / 2))
      const hop = most(cue.swell.map(([, to, size], nth) => (mine(nth) ? size * hump((now - to + 100) / 320) : 0)))
      pose.y = -hop * (big ? 0.36 : 0.24)
      pose.tall += hop * (big ? 0.1 : 0.07)
      break
    }
    case 'clap': { // 가운데로 두 번 맞부딪힌다. 박자를 알면 줄 전체가 박자에 맞춰 커진다
      if (cue.beats) {
        if (!big) grow(pulse(cue.beats, now) * 0.34)
        break
      }
      const meet = time < 0.5 ? hump((time % 0.25) / 0.25) : 0
      pose.x = -side * 0.16 * meet
      pose.wide += meet * 0.12
      pose.tall -= meet * 0.14
      break
    }
    case 'cheer': { // 커진 채로 머문다
      const swell = ease(time / 0.5) * (big ? 1.5 : 1)
      pose.wide += swell * 0.16
      pose.tall += swell * 0.22
      pose.x = side * 0.16 * swell
      break
    }
    case 'crowd': { // 여럿이 제각각 뛰듯이 이어진다
      const on = ease(time / 0.3)
      pose.y = -on * Math.abs(sin(PI * (time * 1.3 + index * 0.4))) * 0.34
      pose.x = side * 0.12 * on
      grow(on * 0.12)
      break
    }
    case 'knock': { // 들어 올렸다가 두드리는 순간에 내리꽂는다
      if (!big) { // 두드릴 때마다 아래로 콕 찍고, 다음 노크 전에 멈춰 있다
        const press = most((cue.beats ?? []).map((beat) => {
          const past = (now - beat) / 1000
          return past <= -0.04 || past >= 0.16 ? 0 : past < 0 ? 1 + past / 0.04 : 1 - ease(past / 0.16)
        }))
        pose.y = press * 0.22
        pose.turn = press * (index ? 6 : -6)
        break
      }
      const last = cue.beats?.findLast((beat) => beat <= now)
      const next = cue.beats?.find((beat) => beat > now)
      const lift = next === undefined ? 0 : (last === undefined ? 1 : ease((now - last - 90) / 130)) * (1 - Math.max(0, 1 - (next - now) / 45) ** 2)
      const down = last === undefined ? 0 : 1 - ease((now - last) / 110)
      pose.y = down * 0.16 - lift * 0.42
      pose.turn = lift * (index ? -8 : 8)
      pose.tall -= down * 0.16
      pose.wide += down * 0.08
      break
    }
    case 'thud': { // 떨어져 납작 눌리고 천천히 펴진다
      const fall = part(time / 0.18)
      const flat = time > 0.18 ? 1 - ease((time - 0.33) / 0.75) : 0
      pose.y = flat * 0.12 - (1 - fall * fall) * 0.8
      pose.wide += flat * 0.3
      pose.tall -= flat * 0.42
      break
    }
    case 'slam': { // 빠르게 내리꽂히고 부르르 울린다
      const fall = part(time / 0.08)
      const after = time - 0.08
      const flat = after > 0 ? 1 - ease(after / 0.22) : 0
      pose.y = -(1 - fall * fall) * 1.7
      pose.wide += flat * 0.4
      pose.tall -= flat * 0.35
      if (after > 0 && after < 0.4) pose.x = sin(after * 16 * PI) * 0.07 * (1 - after / 0.4)
      break
    }
    case 'whistle': {
      if (!big) { // 낮은 물결이 한 번만 지나간다
        pose.y = -hump((time - index * 0.16) / 0.9) * 0.24
        break
      }
      const wave = ((time % 1.7) - index * 0.16) / 0.9
      pose.y = -hump(wave) * 0.6
      pose.turn = wave > 0 && wave < 1 ? sin(2 * PI * wave) * -10 : 0
      break
    }
    case 'breath': { // 숨이 날 때마다 입김처럼 뿌옇게 번진다
      const out = cue.swell
        ? most(cue.swell.map(([from, to, size]) => size * (now < to ? ease((now - from) / (to - from)) : 1 - ease((now - to) / 600))))
        : ease(time / 0.8) - ease(time - 0.8)
      if (!big) { // 흐려지지 않고 벌어졌다 모인다
        pose.x = side * 0.22 * out
        break
      }
      pose.y = -out * 0.1
      pose.blur = out
      break
    }
    case 'fire': { // 불길처럼 일렁이고, 불이 튄 때마다 글자 하나가 솟는다
      const wave = 0.5 + 0.5 * sin(time * (big ? 5.2 : 4) + index * 1.7)
      if (!big) {
        pose.tall += wave * 0.14
        break
      }
      const spark = most((cue.beats ?? []).map((beat, nth) => (nth % count === index ? hump((now - beat + 50) / 180) : 0)))
      pose.y = -spark * 0.15
      pose.tall += wave * 0.14 + spark * 0.1
      pose.wide -= wave * 0.03
      pose.turn = sin(time * 4.1 + index * 2.1) * 3
      break
    }
    case 'flow': {
      if (!big) { // 말 전체가 천천히 오르내린다
        pose.y = sin((2 * PI * time) / 2.4) * 0.11
        break
      }
      const wave = 2 * PI * (time * 0.95 - index * 0.22)
      pose.y = sin(wave) * 0.09
      pose.turn = cos(wave) * 3.2
      break
    }
    case 'shatter': { // "조금"은 쏟아지지 않고, 깨진 순간 글자끼리 어긋난 채로 남는다
      const off = ease((now - brokeAt(cue)) / 70) * (index % 2 ? 1 : -1)
      pose.y = off * 0.08
      pose.turn = off * 9
      break
    }
  }
  return pose
}

// 소리를 낸 동안들. 때를 모르는 줄은 처음 1초로 본다
export const called = (cue: Cue): [number, number][] => cue.spans ?? [[cue.startMs, Math.min(cue.endMs, cue.startMs + 1000)]]
// 말이 넓어진 만큼 앞의 괄호와 뒤의 말을 민다
export function push(line: HTMLElement, before: string, after = before) {
  line.querySelectorAll<HTMLElement>('.before').forEach((node) => { node.style.transform = before && `translateX(-${before})` })
  line.querySelectorAll<HTMLElement>('.after').forEach((node) => { node.style.transform = after && `translateX(${after})` })
}
const PUSHING = new Set<Effect>(['cheer', 'crowd', 'beep', 'blow', 'clap', 'breath'])

// 줄 안의 단어를 now(ms)의 모양으로 그린다
export function paintWord(line: HTMLElement, cue: Cue, effect: Effect, now: number, amount: Amount = {}) {
  const { colored = true, amp = 1, size = 1 } = amount
  const time = (now - cue.startMs) / 1000
  const force = (cue.force ?? 1) * size * amp
  const big = amp >= 1
  paintBeats(line, cue, effect, now, amount)
  if (effect === 'siren') return paintSiren(line, time, colored, big)
  if (effect === 'burst') return paintBurst(line, time, big)
  if (effect === 'shatter' && big) return paintShatter(line, cue, now)

  const letters = [...line.querySelectorAll<HTMLElement>('.moving-letter')]
  let widest = 0
  letters.forEach((letter, index) => {
    const { x, y, wide, tall, turn, blur } = poseOf(effect, cue, now, time, index, letters.length, amp)
    letter.style.transform = `translate(${x * force}em,${y * force}em) rotate(${turn * force}deg) scale(${1 + (wide - 1) * force},${1 + (tall - 1) * force})`
    if (blur !== undefined) {
      letter.style.filter = `blur(${blur * 0.07}em)`
      letter.style.opacity = String(1 - blur * 0.35)
    }
    if (!index || index === letters.length - 1) widest = Math.max(widest, (wide - 1) / 2 + (letters.length > 1 ? Math.max(0, index ? x : -x) : 0))
  })
  if (PUSHING.has(effect)) push(line, `${widest * force}em`)

  // 말 전체가 한 덩어리로 움직이는 것
  const word = line.querySelector<HTMLElement>('.moving-word')!
  const put = (origin: string, transform: string) => {
    word.style.transformOrigin = origin
    word.style.transform = transform
  }
  if (effect === 'fear') word.style.paddingRight = `${(letters.length - 1) * 0.16 + 0.08}em` // 벌어질 자리를 미리 비워 둔다
  if (effect === 'alarm' && big) { // 자명종처럼 좌우로 흔들린다
    const at = time % 1.4
    const shake = at < 0.9 ? sin(at * 10 * PI) * ease(at / 0.06) * ease((0.9 - at) / 0.1) * force : 0
    put('50% 50%', `translateX(${shake * 0.05}em) rotate(${shake * 8}deg)`)
  }
  if (effect === 'honk') { // 울리는 동안 커져서 떤다
    const on = most(called(cue).map(([from, to]) => ease((now - from) / 70) - ease((now - to) / 160))) * force
    const more = on * (big ? 0.6 : 0.36)
    put('50% 70%', `translateX(${big ? sin(time * 22 * PI) * 0.035 * on : 0}em) scale(${1 + more})`)
    push(line, `${(more * word.offsetWidth) / 2}px`)
  }
  if (effect === 'bark') { // 짖을 때마다 고개를 치켜들며 튀어 오른다
    const past = (now - (called(cue).findLast(([from]) => from <= now)?.[0] ?? -Infinity)) / 1000
    const up = hump(past / (big ? 0.26 : 0.3)) * force
    const land = big ? hump((past - 0.26) / 0.14) * force : 0
    if (!big) put('0 100%', `translateX(${up * 0.2}em) rotate(${-up * 8}deg)`) // 고개만 든다
    else put('0 100%', `translate(${up * 0.26}em,${-up * 0.3}em) rotate(${-up * 11}deg) scale(${1 + up * 0.14 + land * 0.05},${1 + up * 0.14 - land * 0.16})`)
    push(line, '0px', `${big ? (up * 0.14 + land * 0.05) * word.offsetWidth : 0}px`)
  }
  if (effect === 'rattle') { // 소리 난 때마다 왼쪽을 축으로 덜컥 흔들린다
    const past = (now - ((cue.beats ?? [cue.startMs + 180]).findLast((beat) => beat <= now) ?? -Infinity)) / 1000
    if (!big) {
      put('0 50%', `rotate(${(past < 0.13 ? -8 * hump(past / 0.13) : 4 * hump((past - 0.13) / 0.13)) * force}deg)`)
      return
    }
    const on = past < 0.36
    const angle = on ? (past < 0.12 ? -18 * hump(past / 0.12) : 7 * hump((past - 0.12) / 0.14)) * force : 0
    put('0 50%', on ? `perspective(6em) translateX(${sin(past * 20 * PI) * 0.035 * (1 - past / 0.36) * force}em) rotateY(${angle}deg)` : '')
    // 앞으로 나온 끝이 뒤의 괄호와 겹치지 않게 민다
    const eye = parseFloat(getComputedStyle(word).fontSize) * 6
    const lean = (angle * PI) / 180
    const width = word.offsetWidth
    push(line, '0px', `${angle < 0 ? Math.max(0, (width * cos(lean) * eye) / (eye + width * sin(lean)) - width) : 0}px`)
  }
  if (effect === 'open') put('0 50%', `perspective(6em) rotateY(${-70 * force * (ease(time / 0.6) - ease((time - 1.3) / 0.5))}deg)`)
  if (effect === 'shut') { // 열린 채로 0.5초 있다가 닫히며 덜컥 멈춘다
    const close = part((time - 0.5) / 0.35)
    const after = time - 0.85
    const jolt = after > 0 && after < 0.25 ? sin(after * 16 * PI) * 0.05 * (1 - after / 0.25) * force : 0
    put('0 50%', `perspective(6em) translateX(${jolt}em) rotateY(${-55 * force * (1 - close * close)}deg)`)
  }
  if (effect === 'scream' && !flySpanOf(cue) && !big) put('50% 80%', `skewX(${-12 * (ease((time - 0.3) / 0.15) - ease((time - 0.65) / 0.35))}deg)`) // 기울었다 돌아온다
  else if (effect === 'scream' && !flySpanOf(cue)) { // 위로 길게 늘어나 떨다가 돌아온다
    const long = ease(time / 0.12) - ease((time - Math.min(0.95, (cue.endMs - cue.startMs) / 1000 - 0.3)) / 0.3)
    put('50% 85%', `translateX(${sin(time * 22 * PI) * 0.035 * long}em) scale(1,${1 + long * 0.75})`)
  }
}

// 글자는 제자리에 있고 빨강과 파랑이 1초에 한 바퀴 밀려간다. 더 빠르면 광과민성 기준(1초에 3번)에 가까워진다.
// "조금"은 밀려가지 않고 말 전체가 3초에 한 번 빨강과 파랑을 오간다. 두 색은 자막 옵션에서 바꿀 수 있다
const [RED, BLUE] = ['var(--siren-red, #ff5050)', 'var(--siren-blue, #4da3ff)']
function paintSiren(line: HTMLElement, time: number, colored: boolean, big: boolean) {
  const { style } = line.querySelector<HTMLElement>('.whole')!
  if (!big) {
    style.color = colored ? `color-mix(in srgb, ${BLUE} ${50 - 50 * cos((2 * PI * time) / 3)}%, ${RED})` : ''
    return
  }
  style.color = colored ? 'transparent' : ''
  style.textShadow = colored ? 'none' : ''
  style.filter = colored ? 'var(--rim-filter, none)' : ''
  style.backgroundImage = colored ? `linear-gradient(90deg,${RED} 0 46%,${BLUE} 50% 96%,${RED})` : ''
  style.backgroundSize = colored ? '7.2em 100%' : ''
  style.backgroundRepeat = colored ? 'repeat-x' : ''
  style.backgroundPosition = colored ? `${(time * 7.2) % 7.2}em 0` : ''
  style.backgroundClip = colored ? 'text' : ''
}

// 폭발: 글자마다 여섯 조각으로 터져 흩어진 뒤 제 글자로 돌아온다. 무슨 소리인지는 읽혀야 해서 사라진 채로 두지 않는다. "조금"은 살짝 갈라졌다 붙는다
function paintBurst(line: HTMLElement, time: number, big: boolean) {
  const go = (time - 0.12) / (big ? 0.8 : 0.6)
  const apart = go > 0 && go < 1
  const far = big ? 1.5 * (1 - (1 - part(go)) ** 2.4) : 0.16 * hump(go)
  line.querySelectorAll<HTMLElement>('.solid').forEach(({ style }) => {
    style.visibility = apart ? 'hidden' : ''
    style.opacity = String(big && time > 0.12 ? ease((time - 0.92) / 0.2) : 1)
    style.transform = time > 0.12 ? '' : `scale(${1 + (big ? 0.4 : 0.15) * hump(time / 0.24)})`
  })
  line.querySelectorAll<HTMLElement>('.bit').forEach(({ style }, nth) => {
    const [, angle, , turn] = SHARDS[nth % SHARDS.length]
    const way = (angle * PI) / 180
    style.visibility = apart ? 'visible' : 'hidden'
    style.opacity = String(big ? (1 - part(go)) ** 1.2 : 1)
    style.transform = `translate(${cos(way) * far}em,${sin(way) * far * 0.7}em) rotate(${turn * far * 2}deg)`
  })
}

// 깨진 때(ms). 모르는 줄은 뜨고 0.15초 뒤로 본다
const brokeAt = (cue: Cue) => cue.beats?.[0] ?? cue.startMs + 150
// 깨진 순간에는 금만 가서 읽을 수 있고, 줄이 끝날 때 여섯 조각으로 쏟아진다
function paintShatter(line: HTMLElement, cue: Cue, now: number) {
  const broke = brokeAt(cue)
  const falls = Math.max(cue.endMs - SHATTER.fall * 1000, broke + 300)
  tear(line, ease((now - broke) / 80), part((now - falls) / (SHATTER.fall * 1000)))
}
// 줄을 여섯 조각으로 가른다. crack은 금이 간 정도, go는 쏟아진 정도(0~1)
export function tear(line: HTMLElement, crack: number, go: number) {
  const far = go * go
  line.querySelector<HTMLElement>('.whole')!.style.visibility = crack > 0 ? 'hidden' : ''
  // 빈 상자만 남지 않게 조각과 함께 흐려진다. 테두리와 빛은 스타일이 --left를 보고 흐린다(caption-look.css)
  line.style.background = go > 0 ? `color-mix(in srgb, var(--caption-back) ${(1 - far) * 100}%, transparent)` : ''
  line.style.setProperty('--left', `${(1 - far) * 100}%`)
  line.querySelectorAll<HTMLElement>('.shard').forEach(({ style }, index) => {
    const [, angle, distance, turn, [x, y]] = SHARDS[index]
    const way = (angle * PI) / 180
    style.visibility = crack > 0 ? 'visible' : 'hidden'
    style.opacity = String(Math.max(0, 1 - far * 1.1))
    style.filter = go ? `blur(${far * 2.2}px)` : ''
    style.transform = `translate(${x * crack}em,${y * crack}em) translate(${cos(way) * distance * far}px,${(sin(way) * distance * 0.6 + 26) * far}px) rotate(${(index % 2 ? 2.2 : -2.2) * crack + turn * far}deg) scale(${1 - far * 0.32})`
  })
}

// 물건의 움직임 경로(path)가 있으면 elapsed(ms)에 맞춰 자리를 보간한다
function spotAt(fly: NonNullable<NonNullable<Cue['words']>[number]['fly']>, elapsedMs: number): [number, number] {
  if (!fly.path?.length) return [fly.x, fly.y]
  const [x, y] = between(fly.path, elapsedMs)
  return [x, y]
}

const DROPS = new Set<Effect>(['slam', 'burst', 'hit', 'thud', 'open', 'shut']) // 튀어나온 뒤 바닥으로 떨어진다
const HARD = new Set<Effect>(['slam', 'burst'])
const RINGS = new Set<Effect>(['ring', 'phone', 'alarm', 'doorbell', 'bell', 'beep', 'honk', 'blow'])

// 큰 소리는 글자도 크다
export const flyScaleOf = (cue: Cue) => 0.7 + 0.3 * (cue.force ?? 1) ** 2

// 물건에서 튀어나온 글자를 now(ms)의 모양으로 그린다. box는 영상 그림이 놓인 자리다.
export function paintFly(node: HTMLElement, cue: Cue, now: number, box: DOMRect) {
  const word = cue.words!.find((item) => item.effect && item.fly)!
  const effect = word.effect!
  const fly = word.fly!
  const span = flySpanOf(cue)!
  const time = (now - span.startMs) / 1000
  const [rawX, rawY] = spotAt(fly, now - span.startMs)
  const half = Math.min(0.5, (node.offsetWidth * 0.9) / box.width)
  const inside = (value: number) => Math.max(half, Math.min(1 - half, value))
  const x = inside(rawX) // 끝에 있는 물건이면 글자가 잘리지 않을 만큼 안으로 들인다
  const put = (left: number, top: number, opacity: number, transform: string) => {
    node.style.left = `${box.left + left * box.width}px`
    node.style.top = `${box.top + top * box.height}px`
    node.style.opacity = String(opacity)
    node.style.transform = `translate(-50%,-50%) ${transform}`
  }
  const letters = [...node.querySelectorAll<HTMLElement>('.moving-letter')]
  if (DROPS.has(effect)) {
    // 튀어나와 0.5초부터 바닥(또는 fly.to)까지 점점 빠르게 떨어지고 한 번 작게 튄다. 약한 소리는 덜 커진다
    const big = HARD.has(effect) ? 1 : 0.55
    const [wide, tall, turn, opacity] = between(DROP, time)
    const floor = (fly.to?.y ?? 1) - (node.offsetHeight / 2 + 4) / box.height
    const landX = inside(fly.to?.x ?? x)
    const fall = part((time - 0.5) / 0.42) ** 2
    const across = part((time - 0.5) / 0.7)
    const hop = hump((time - 0.92) / 0.28) * 0.05
    const lean = fly.to ? Math.sign(landX - x) * 8 * across : 0
    put(x + (landX - x) * across, rawY + Math.max(0, floor - rawY) * fall - hop, opacity, `rotate(${turn + lean}deg) scale(${1 + (wide - 1) * big},${1 + (tall - 1) * big})`)
  } else if (RINGS.has(effect)) {
    const [up, size, opacity] = between(RING, time)
    put(x, Math.max(0.14, rawY - 0.16) + up / box.height, opacity, `scale(${size})`)
    letters.forEach((letter, index) => {
      const wave = swing(time - index * 0.08)
      letter.style.transform = `translateY(${-wave * 0.13}em) rotate(${wave * 6}deg)`
    })
  } else if (effect === 'scream') {
    // 0.78초는 읽게 두고, 먼 쪽 끝으로 날아가 화면을 나간다
    const go = part((Math.max(0, time - 0.78) / 0.72 - 0.36) / 0.61)
    const way = x > 0.5 ? -1 : 1
    const size = Math.min(1, 0.5 + time * 4)
    put(x + way * go * go * 1.2, rawY - go * go * 0.05, 1, `skewX(${-way * go * 24}deg) scale(${size * (1 + go * 0.62)},${size * (1 - go * 0.2)})`)
  } else {
    // 웃음, 박수, 환호, 휘파람, 흐느낌: 얼굴을 가리지 않게 머리 위에서 떠오른다. 자막이 있는 아래쪽으로는 내려가지 않는다. 물은 가릴 얼굴이 없어 더 가까이 붙인다
    const life = (span.endMs - span.startMs) / 1000
    put(x, Math.max(0.1, Math.min(0.66, rawY - (effect === 'flow' ? 0.12 : 0.24)) - ease(time / life) * 0.05), Math.min(1, time / 0.15, Math.max(0, life - time) / 0.25), '')
    letters.forEach((letter, index) => {
      let [left, top, size] = [0, 0, 1]
      if (effect === 'laugh') top = -hump((time - index * 0.16) / 0.4) * 0.3
      if (effect === 'whistle') top = -hump(time - index * 0.2) * 0.3
      if (effect === 'sad') top = ease(time / 1.6 - index * 0.15) * 0.12
      if (effect === 'flow') { // 끓으면 글자가 거품처럼 차례로 솟고, 그 밖의 물은 위에서 한 글자씩 흘러내린다
        if (fly.text === '보글보글') [top, size] = [-Math.max(0, sin(time * 8 - index * 0.8)) * 0.4, ease((time - index * 0.1) / 0.16)]
        else [top, size] = [(ease((time - index * 0.12) / 0.3) - 1) * 0.6 + sin(time * 5 - index) * 0.05, ease((time - index * 0.12) / 0.14)]
      }
      if (effect === 'cheer' || effect === 'crowd') size = 1 + ease(time / 0.5) * 0.3
      if (effect === 'clap' && time < 0.5) left = ((letters.length - 1) / 2 - index) * 0.2 * hump((time % 0.25) / 0.25)
      letter.style.transform = `translate(${left}em,${top}em) scale(${size})`
    })
  }
}

// 음악 막대 다섯 개의 높이(0~1)와 박자에 맞춘 크기. 앞뒤 0.5초를 고르게 섞어 깜빡이지 않고 오르내린다
export function barsAt(music: Music, startMs: number, now: number) {
  const at = (now - startMs) / music.stepMs
  const step = Math.floor(at)
  const share = at - step
  const level = (index: number, bar: number) => Number(music.bars[Math.max(0, index) * 5 + bar] ?? 0) / 9
  const heights = [0, 1, 2, 3, 4].map((bar) => {
    const sum = [-2, -1, 0, 1, 2].reduce((total, near) => total + level(step + near, bar) * (1 - share) + level(step + near + 1, bar) * share, 0)
    return 0.12 + (0.88 * sum) / 5
  })
  return { heights, scale: 1 + 0.45 * pulse(music.beats ?? [], now) }
}
