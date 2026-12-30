import { soundOf, type LineLook, type Preset, type Way } from './look'
import { called, ease, hump, most, paintBeats, paintWord, part, push, tear, type Amount } from './motion'
import type { Cue, Effect } from './types'

// 스타일마다 다른 효과음의 움직임. "언제"는 소리에서 온다(hitsOf). "어떻게"만 스타일과 사용자가 고른 움직임이 정한다.
// 기본은 motion.ts를 그대로 쓰고, 다른 스타일도 그 움직임의 뜻을 따르며 크기와 끊김, 빛, 둘레의 선만 더한다.
// motion.ts처럼 시각만으로 모양을 정한다. 설정이 바뀌면 줄을 새로 그리므로(CaptionLine의 key) 앞의 모양이 남지 않는다.

const { sin, cos, PI, max, min, abs, floor } = Math
const FRAMES = 12 // 만화는 1초에 12장으로 끊어 움직인다

// 소리 한 번: 시작, 가장 큰 때, 잦아들기 시작하는 때(초), 크기(0~1). 예: 노크 2번이면 두 개다
type Hit = { from: number; peak: number; fade: number; size: number }
const hit = (from: number, rise: number, hold = rise, size = 1): Hit => ({ from, peak: from + rise, fade: from + max(rise, hold), size })
const beatHit = (ms: number): Hit => ({ from: ms / 1000 - 0.05, peak: ms / 1000, fade: ms / 1000 + 0.02, size: 1 })

function hitsOf(cue: Cue, effect: Effect): Hit[] {
  const [start, end] = [cue.startMs / 1000, cue.endMs / 1000]
  const every = (step: number, rise: number, hold: number) => {
    const hits: Hit[] = []
    for (let at = start; at < end; at += step) hits.push(hit(at, rise, hold))
    return hits
  }
  if (cue.swell) return cue.swell.map(([from, to, size]) => ({ from: from / 1000, peak: to / 1000, fade: to / 1000, size: 0.35 + 0.65 * size }))
  if (cue.beats) return cue.beats.map(beatHit)
  switch (effect) {
    case 'bark': case 'meow': case 'honk':
      return called(cue).map(([from, to]) => ({ from: from / 1000, peak: from / 1000 + min(0.12, (to - from) / 3000), fade: to / 1000, size: 1 }))
    case 'phone': return every(2, 0.06, 1)
    case 'alarm': return every(1.4, 0.06, 0.9)
    case 'beep': return every(1.5, 0.2, 0.8)
    case 'blow': return every(1.5, 0.12, 0.6)
    case 'doorbell': return every(2.2, 0.15, 0.2).flatMap((one) => [one, hit(one.from + 0.45, 0.15, 0.2)])
    case 'whistle': return every(1.7, 0.4, 1)
    case 'scream': return [hit(start, 0.12, min(0.95, end - start - 0.3))]
    case 'bell': case 'slam': case 'burst': return [hit(start, 0.1)]
    case 'thud': case 'hit': return [hit(start, 0.2)]
    case 'open': return [hit(start, 0.6, 1.3)]
    case 'shut': return [hit(start + 0.5, 0.35)]
    case 'rattle': case 'shatter': return [beatHit(cue.startMs + 180)]
    case 'clap': return [beatHit(cue.startMs + 120), beatHit(cue.startMs + 370)]
    case 'sad': case 'breath': return [hit(start, 0.8)]
    default: return [hit(start, 0.3, end - start)]
  }
}
// 오래 이어지는 소리(물, 환호)에 튀는 움직임을 고르면 0.9초마다 한 번씩 움직인다
const again = (hits: Hit[]) => hits.flatMap((one) => {
  if (one.fade - one.peak <= 1.2) return [one]
  const split: Hit[] = []
  for (let at = one.from; at < one.fade; at += 0.9) split.push(hit(at, 0.12, 0.3))
  return split
})

const levelOf = (one: Hit, time: number, down: number, rise = one.peak - one.from) =>
  time < one.from ? 0 : one.size * (time < one.peak ? ease((time - one.from) / rise) : 1 - ease((time - one.fade) / down))
// 지금 소리가 얼마나 나는지(0~1), 몇 번째인지, 가장 큰 때부터 지난 초. down은 잦아드는 데 걸리는 초다
function heard(hits: Hit[], time: number, down: number) {
  const nth = hits.findLastIndex((one) => time >= one.from)
  return { loud: most(hits.map((one) => levelOf(one, time, down))), nth, past: nth < 0 ? 9 : time - hits[nth].peak }
}
const spring = (past: number, turns = 2.2, fade = 1.1) => (past < 0 ? 0 : cos(past * turns * 2 * PI) * max(0, 1 - past / fade) ** 2) // 흔들리다 잦아든다
const fading = (past: number, length: number) => (past < 0 || past > length ? 0 : 1 - past / length)

const put = (node: HTMLElement, x = 0, y = 0, turn = 0, wide = 1, tall = wide) => {
  node.style.transform = `translate(${x}em,${y}em) rotate(${turn}deg) scale(${wide},${tall})`
}

// 그릴 줄. boxed면 글자가 아니라 상자(말풍선, 이름표)가 움직인다
type Stage = {
  line: HTMLElement
  word: HTMLElement
  letters: HTMLElement[]
  marks: HTMLElement[] // 만화의 튀는 선이나 이름표의 물결
  cue: Cue
  effect: Effect
  hits: Hit[]
  slow: Hit[] // 0.4초보다 촘촘한 소리를 건너뛴 것. 전체가 1초에 3번 넘게 번쩍이지 않게 한다
  start: number
  amount: Amount
}
const glow = ({ slow }: Stage, time: number, down: number) => most(slow.map((one) => levelOf(one, time, down, max(0.08, one.peak - one.from))))
const pushBy = ({ line, word }: Stage, share: number) => push(line, `${(share * word.offsetWidth) / 2}px`)

// ── 스타일의 움직임 ──
const LIVELY = new Set<Effect>(['laugh', 'clap', 'crowd', 'cheer', 'bark', 'meow', 'doorbell', 'bell', 'ring', 'phone', 'alarm', 'beep', 'honk', 'blow', 'whistle']) // 팡 하고 나와도 어울리는 소리. 사이렌은 글자를 키우면 흐르는 색이 안 보여서 뺀다
const LOUD = new Set<Effect>(['doorbell', 'bell', 'ring', 'phone', 'alarm', 'beep', 'honk', 'blow', 'bark', 'clap', 'knock', 'scream', 'siren', 'slam', 'thud', 'hit', 'burst', 'shut', 'rattle', 'shatter']) // 둘레로 퍼지는 소리. 선과 물결은 여기에만 그린다
const INNER = new Set<Effect>(['laugh', 'crowd', 'doorbell', 'whistle', 'flow', 'fire', 'sad', 'cheer', 'meow']) // 만화에서 글자도 따로 움직이는 소리
const STRUCK = new Set<Effect>(['bell', 'ring', 'burst', 'slam', 'thud', 'hit', 'shut', 'shatter']) // 한 번 부딪히고 마는 소리
const FALLS = new Set<Effect>(['slam', 'thud', 'hit']) // 떨어지는 것은 짧아서 끊으면 안 보인다
const RINGING = new Set<Effect>(['phone', 'alarm', 'beep', 'honk', 'blow', 'scream', 'siren']) // 소리가 나는 동안 물결이 되풀이된다

const plain = ({ line, cue, effect, amount }: Stage, time: number, more: Amount = {}) => paintWord(line, cue, effect, time * 1000, { ...amount, ...more })
// 팡 하고 커졌다 제 크기로 온다
const popped = (share: number) => (share <= 0 ? 0 : share < 1 ? 1 + 2.7 * (share - 1) ** 3 + 1.7 * (share - 1) ** 2 : 1)

const STYLES: Record<Exclude<Preset, 'basic'>, (stage: Stage, time: number, size: number) => void> = {
  // 예능: 기본의 1.35배. 신나는 소리는 글자가 하나씩 팡 하고 나온다
  show(stage, time, size) {
    const { effect, letters, line, start, hits } = stage
    plain(stage, time, { size: ['open', 'shut', 'rattle'].includes(effect) ? 1.1 : 1.35 })
    if (LIVELY.has(effect)) letters.forEach((letter, index) => { letter.style.scale = String(popped((time - start - index * 0.05) / 0.28)) })
    if (effect === 'burst') put(line, 0, 0, 0, 1 + 0.3 * heard(hits, time, 0.5).loud * size)
    if (effect === 'shatter') put(line, 0, 0, 0, 1 + 0.3 * hump((time - hits[0].peak + 0.05) / 0.4) * size) // 깨지는 순간 팡 하고 커진다
    if (effect === 'siren') put(line, 0, -0.3 * hump(((time - start) % 1) / 0.45) * size) // 색이 한 바퀴 돌 때마다 튄다
  },
  // 영화: 기본의 0.55배로 잔잔하게. 소리가 나면 밝아졌다가 천천히 잦아든다
  film(stage, time, size) {
    const { cue, effect, letters, line, start, hits, amount } = stage
    const now = time - start
    const soft = effect === 'siren' || effect === 'burst'
    if (soft) plain(stage, time, { amp: min(amount.amp ?? 1, 0.5) })
    else plain(stage, time, { size: 0.55 })
    line.style.opacity = String(min(ease(now / (LOUD.has(effect) ? 0.1 : 0.35)), ease((cue.endMs / 1000 - time) / 0.35)))
    if (soft || effect === 'breath') return
    const bright = glow(stage, time, 0.9)
    letters.forEach((letter, index) => {
      let light = bright
      if (['whistle', 'flow', 'crowd'].includes(effect)) light = 0.5 + 0.5 * sin(2 * PI * (now * 0.5 - index * 0.16)) // 빛이 글자를 따라 지나간다
      if (effect === 'fire') light = 0.5 + 0.5 * sin(now * 2.6 + index * 1.9)
      if (effect === 'sad') light = 1 - heard(hits, time, 0.5).loud
      letter.style.opacity = String(1 - 0.38 * (1 - light) * size)
    })
  },
  // 만화: 말풍선이 끊어지듯 움직인다. 울리거나 부딪히는 소리에만 둘레에 선이 튄다
  toon(stage, time, size) {
    const { effect, start, hits } = stage
    const now = floor((time - start) * FRAMES) / FRAMES
    const step = start + now
    const { loud, past } = heard(hits, step, 0.2)
    if (effect === 'siren') plain(stage, time)
    else if (effect === 'burst' || effect === 'shatter') plain(stage, step)
    else if (INNER.has(effect)) plain(stage, step, { size: 0.5 })
    layBox(stage, boxOf(stage, FALLS.has(effect) ? time : step), size)
    const dash = !LOUD.has(effect) ? 0 : effect === 'siren' ? 0.5 + 0.5 * sin(2 * PI * now) : STRUCK.has(effect) ? (past < 0 || past > 8 ? 0 : max(0, 1 - past / 0.6)) : loud
    dashes(stage, dash)
  },
  // 이름표: 글자는 가만히 있고 이름표가 통째로 움직인다. 울리거나 부딪히는 소리에만 물결이 퍼진다
  tag(stage, time, size) {
    const { effect, hits } = stage
    const box = boxOf(stage, time)
    if (effect === 'siren') plain(stage, time)
    if (effect === 'shatter') { // 깨진 순간 한쪽이 떨어져 매달린 채로 남는다
      const past = time - hits[0].peak
      box.origin = '6% 0'
      box.turn = past < 0 ? 0 : 20 - 20 * spring(past, 1.1, 1.6)
    }
    layBox(stage, box, size)
    ripples(stage, time, size, !LOUD.has(effect) ? [] : hits.flatMap((one) => {
      const born = [one.peak]
      if (RINGING.has(effect)) for (let at = one.peak + 0.5; at <= one.fade; at += 0.5) born.push(at)
      return born
    }))
  },
  // 네온: 기본의 0.6배로 하고 빛이 따라 켜진다
  neon(stage, time, size) {
    const { effect, letters, line, start, hits } = stage
    const now = time - start
    const all = glow(stage, time, 0.5)
    const strong = ['scream', 'slam', 'thud', 'hit', 'burst'].includes(effect) ? 1.7 : 1
    const count = letters.length
    const broken = effect === 'shatter' ? time - hits[0].peak : 0
    let sum = 0
    if (effect === 'siren') plain(stage, time)
    else if (effect !== 'shatter') plain(stage, time, { size: 0.6 })
    letters.forEach((letter, index) => {
      let light = all
      if (effect === 'laugh') light = most(hits.map((one, nth) => (nth % count === index ? levelOf(one, time, 0.55) : 0))) // 튀는 글자에 불이 켜진다
      if (effect === 'doorbell') {
        const { loud, nth } = heard(hits, time, 0.5)
        light = index < count / 2 === (nth % 2 === 0) ? loud : 0
      }
      if (['whistle', 'flow', 'crowd'].includes(effect)) light = (0.5 + 0.5 * sin(2 * PI * (now * (effect === 'crowd' ? 1.1 : 0.7) - index * 0.22))) ** 2
      if (effect === 'fire') {
        const { loud, nth } = heard(hits, time, 0.3)
        light = 0.35 + 0.35 * sin(now * 5 + index * 1.7) + 0.3 * (nth % count === index ? loud : 0)
      }
      if (effect === 'sad') light = 1 - heard(hits, time - index * 0.08, 0.4).loud // 흐느낄 때마다 불이 꺼져 간다
      if (effect === 'open') light = ease((now - index * 0.3) / 0.3)
      if (effect === 'shut') light = 1 - ease((now - 0.5 - index * 0.15) / 0.15)
      if (effect === 'shatter') { // 깨진 간판처럼 몇 글자가 꺼지고 기운 채로 남는다
        const odd = index % 2 === 1
        light = broken < 0 ? 1 : odd ? 1 - ease(broken / 0.1) : 1 - 0.35 * ease(broken / 0.1)
        put(letter, 0, broken >= 0 && odd ? 0.12 * size : 0, broken < 0 ? 0 : (odd ? 12 : -3) * size)
      }
      sum += light / count
      letter.style.opacity = String(1 - (line.matches('.back-toon, .back-tag') ? 0.2 : 0.42) * (1 - light) * size) // 밝은 바탕에서는 덜 흐리게 해야 읽힌다
      if (effect !== 'siren') letter.style.textShadow = `var(--outline, 0 0 0 transparent),0 0 .1em var(--glow),0 0 ${(0.25 + 0.65 * light * strong) * size}em var(--glow)${light > 0.3 ? `,0 0 ${1.5 * light * strong * size}em var(--glow)` : ''}`
    })
    // 상자의 빛. 빛나는 상자를 고른 때만 보인다(caption-look.css)
    if (effect !== 'siren') {
      line.style.setProperty('--ring', `${Math.round(30 + 60 * sum * size)}%`)
      line.style.setProperty('--halo', `${0.9 * sum * size}em`)
    }
  },
}

type Box = { x: number; y: number; turn: number; wide: number; tall: number; origin: string; open: number; mist: number }
// 상자가 통째로 움직일 때의 모양. 소리마다 기본의 움직임을 상자 하나의 움직임으로 옮긴 것이다
function boxOf({ cue, effect, hits }: Stage, time: number): Box {
  const now = time - cue.startMs / 1000
  const { loud, nth, past } = heard(hits, time, 0.24)
  const way = nth % 2 ? 1 : -1
  const box: Box = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, origin: '50% 50%', open: 0, mist: 0 }
  const grow = (share: number) => { box.wide = box.tall = 1 + share }
  const last = hits.findLast((one) => one.peak <= time)
  switch (effect) {
    case 'laugh': // "하"마다 들썩인다
      box.y = -0.34 * loud
      box.turn = 4 * loud * way
      break
    case 'crowd': {
      const wave = sin(PI * now * 1.4)
      box.y = -0.32 * abs(wave) * loud
      box.turn = 5 * wave * loud
      break
    }
    case 'doorbell': // 딩은 앞쪽이 높이, 동은 뒤쪽이 낮게
      box.y = -(nth % 2 ? 0.18 : 0.42) * loud
      box.turn = (nth % 2 ? -6 : 6) * loud
      break
    case 'bell': case 'ring':
      box.origin = '50% -90%'
      box.turn = 15 * spring(past, 1.6, 1.8)
      break
    case 'phone':
      box.x = 0.06 * sin(now * 56) * loud
      box.turn = 3 * sin(now * 56) * loud
      break
    case 'alarm':
      box.x = 0.05 * sin(now * 10 * PI) * loud
      box.turn = 9 * sin(now * 10 * PI) * loud
      break
    case 'knock': { // 들었다가 두드리는 순간 내리꽂는다
      const next = hits.find((one) => one.peak > time)
      const down = last ? 1 - ease((time - last.peak) / 0.11) : 0
      const lift = next ? (last ? ease((time - last.peak - 0.09) / 0.13) : 1) * (1 - max(0, 1 - (next.peak - time) / 0.045) ** 2) : 0
      box.y = 0.16 * down - 0.36 * lift
      box.turn = -5 * lift
      box.wide = 1 + 0.06 * down
      box.tall = 1 - 0.16 * down
      break
    }
    case 'clap': grow(0.18 * loud); break
    case 'cheer': grow(0.2 * loud); break
    case 'beep': grow(0.24 * loud); break
    case 'honk':
      grow(0.24 * loud)
      box.x = 0.035 * sin(now * 22 * PI) * loud
      break
    case 'blow':
      box.wide = 1 + 0.15 * loud
      box.tall = 1 - 0.06 * loud
      break
    case 'scream':
      box.origin = '50% 85%'
      box.tall = 1 + 0.5 * loud
      box.wide = 1 - 0.04 * loud
      box.x = 0.035 * sin(now * 22 * PI) * loud
      break
    case 'meow': { // 떨지 않고 부드럽게 늘어났다 돌아온다
      const up = most(hits.map((one) => hump((time - one.from) / max(0.24, one.fade - one.from))))
      box.origin = '50% 90%'
      box.tall = 1 + 0.38 * up
      box.wide = 1 - 0.06 * up
      box.y = -0.08 * up
      break
    }
    case 'bark': { // 짖을 때마다 고개를 치켜든다
      const up = most(hits.map((one) => hump((time - one.from) / 0.26)))
      const land = most(hits.map((one) => hump((time - one.from - 0.26) / 0.14)))
      box.origin = '0 100%'
      box.x = 0.16 * up
      box.y = -0.28 * up
      box.turn = -10 * up
      box.tall = 1 - 0.1 * land
      break
    }
    case 'sad': case 'far': {
      const drop = heard(hits, time, 0.15).loud
      box.y = 0.28 * drop
      box.turn = 5 * drop
      break
    }
    case 'breath':
      box.mist = heard(hits, time, 0.6).loud
      box.y = -0.1 * box.mist
      break
    case 'whistle': { // 높이 솟았다 미끄러져 내려온다
      const share = (now % 1.7) / 1.15
      box.y = -0.5 * hump(share)
      box.turn = share < 1 ? -8 * sin(2 * PI * share) : 0
      break
    }
    case 'flow': { // 물에 뜬 것처럼 낮고 느리게
      const wave = 2 * PI * now * 0.5
      box.y = 0.1 * sin(wave)
      box.turn = 2.5 * cos(wave)
      box.x = 0.14 * sin(wave / 2)
      break
    }
    case 'fire':
      box.origin = '50% 95%'
      box.tall = 1 + 0.14 * (0.5 + 0.5 * sin(now * 5.2)) + 0.1 * loud
      box.wide = 1 - 0.02 * sin(now * 6.7)
      box.turn = 1.6 * sin(now * 4.1)
      break
    case 'thud': case 'hit': { // 눌렸다 천천히 펴진다
      const fall = part(now / 0.18)
      const flat = now < 0.18 ? 0 : 1 - ease((now - 0.33) / 0.75)
      box.origin = '50% 100%'
      box.y = -0.8 * (1 - fall * fall)
      box.wide = 1 + 0.16 * flat
      box.tall = 1 - 0.36 * flat
      break
    }
    case 'slam': { // 빠르게 꽂히고 울린다
      const fall = part(now / 0.08)
      const after = now - 0.08
      const flat = after < 0 ? 0 : 1 - ease(after / 0.22)
      box.y = -1.7 * (1 - fall * fall)
      box.wide = 1 + 0.1 * flat
      box.tall = 1 - 0.3 * flat
      box.x = after > 0 && after < 0.4 ? 0.08 * sin(after * 16 * PI) * (1 - after / 0.4) : 0
      break
    }
    case 'burst':
      grow(0.4 * heard(hits, time, 0.5).loud)
      box.turn = 5 * spring(past, 3, 0.8)
      break
    case 'rattle': {
      const after = time - (last?.peak ?? -9)
      box.origin = '0 50%'
      if (after >= 0.36) break
      box.open = after < 0.12 ? 26 * hump(after / 0.12) : -10 * hump((after - 0.12) / 0.14)
      box.x = 0.04 * sin(after * 20 * PI) * (1 - after / 0.36)
      break
    }
    case 'open':
      box.origin = '0 50%'
      box.open = 46 * loud
      break
    case 'shut': {
      const close = part((now - 0.5) / 0.35)
      const after = now - 0.85
      box.origin = '0 50%'
      box.open = 46 * (1 - close * close)
      box.x = after > 0 && after < 0.25 ? 0.05 * sin(after * 16 * PI) * (1 - after / 0.25) : 0
      break
    }
  }
  return box
}
function layBox({ line }: Stage, box: Box, size: number) {
  line.style.transformOrigin = box.origin
  line.style.transform = `perspective(20em) translate(${box.x * size}em,${box.y * size}em) rotate(${box.turn * size}deg) rotateY(${box.open * size}deg) scale(${1 + (box.wide - 1) * size},${1 + (box.tall - 1) * size})`
  line.style.filter = box.mist ? `blur(${0.06 * box.mist * size}em)` : ''
  line.style.opacity = String(1 - 0.3 * box.mist * size)
}
// 만화: 상자 둘레로 선이 튄다. dash는 0~1이다
function dashes({ line, marks }: Stage, dash: number) {
  const [wide, tall] = [line.offsetWidth / 2 + 6, line.offsetHeight / 2 + 6]
  const out = (0.25 + 0.45 * (1 - dash)) * 14
  marks.forEach(({ style }, index) => {
    const way = ((index + 0.5) / marks.length) * 2 * PI
    style.opacity = String(dash > 0.08 ? min(1, dash * 1.6) : 0)
    style.transform = `translate(-50%,-50%) translate(${cos(way) * (wide + out)}px,${sin(way) * (tall + out)}px) rotate(${(way * 180) / PI}deg)`
  })
}
// 이름표: born(초)마다 물결이 하나씩 퍼진다
function ripples({ marks }: Stage, time: number, size: number, born: number[]) {
  const live = born.filter((at) => time >= at && time - at < 0.7).slice(-marks.length)
  marks.forEach(({ style }, index) => {
    const share = live[index] === undefined ? 1 : (time - live[index]) / 0.7
    style.opacity = String(0.85 * (1 - share))
    style.inset = `${-0.75 * ease(share) * size - 0.05}em`
  })
}

// ── 사용자가 직접 고른 움직임 ── 때는 그대로 두고 방식만 바꾼다
// 글자나 말이 움직이는 스타일(기본, 예능, 영화, 네온)
function wayByLetter(stage: Stage, way: Way, time: number, size: number, pops: boolean) {
  const { line, word, letters, effect, start, hits } = stage
  const now = time - start
  const count = letters.length
  const { loud, nth, past } = heard(hits, time, 0.24)
  let widest = 0
  letters.forEach((letter, index) => {
    const pop = pops ? popped((now - index * 0.05) / 0.28) : 1
    const side = index - (count - 1) / 2
    const turned = (index + nth) % 2 ? 1 : -1
    let [x, y, turn, wide, tall] = [0, 0, 0, 1, 1]
    if (way === 'up') {
      const up = loud * (effect === 'laugh' && turned < 0 ? 0.25 : 1)
      y = -0.62 * up
      turn = 14 * up * turned
      tall = 1 + 0.15 * up
    }
    if (way === 'tall') {
      tall = 1 + loud
      wide = 1 + 0.12 * loud
      x = effect === 'scream' ? sin(now * 44 + index) * 0.035 * loud : 0
      turn = side * 9 * loud
    }
    if (way === 'wide') {
      wide = 1 + 0.45 * loud
      x = side * 0.42 * loud
    }
    if (way === 'wave') {
      const at = 2 * PI * (now * (effect === 'flow' ? 0.9 : 0.75) - index * 0.2)
      y = sin(at) * (effect === 'flow' ? 0.24 : 0.42) * loud
      turn = cos(at) * 12 * loud
    }
    if (!index || index === count - 1) widest = max(widest, (wide - 1) / 2 + (count > 1 ? max(0, index ? x : -x) : 0))
    put(letter, x * size, y * size, turn * size, pop * (1 + (wide - 1) * size), pop * (1 + (tall - 1) * size))
  })
  let [x, y, turn, scale] = [0, 0, 0, 1]
  const turned = nth % 2 ? 1 : -1
  if (way === 'grow') {
    const up = heard(hits, time, effect === 'clap' ? 0.22 : 0.16).loud
    scale = 1 + (effect === 'clap' ? 0.34 : 0.55) * up
    turn = effect === 'cheer' ? 0 : 5 * up * turned
  }
  if (way === 'down') {
    const next = hits.find((one) => one.peak > time)
    const lift = next && nth >= 0 ? hump((past - 0.06) / max(0.1, next.peak - hits[nth].peak - 0.06)) : 0
    y = 0.16 * loud - 0.4 * lift
    scale = 1 + 0.3 * loud
  }
  if (way === 'swing') {
    turn = effect === 'alarm' ? 15 * sin(now * 30) * loud : 20 * spring(past, 1.7, 1.8)
    scale = 1 + 0.2 * loud
    word.style.transformOrigin = '50% 0'
  }
  if (way === 'buzz') {
    x = sin(now * 56) * 0.07 * loud
    turn = 5 * sin(now * 56) * loud
    scale = 1 + 0.22 * loud
  }
  if (way === 'side') {
    turn = 13 * loud * turned
    x = 0.1 * loud * turned
  }
  put(word, x * size, y * size, turn * size, 1 + (scale - 1) * size)
  push(line, `${((word.offsetWidth * (scale - 1)) / 2 + widest * parseFloat(getComputedStyle(word).fontSize)) * size}px`)
}
// 만화
function wayByToon(stage: Stage, way: Way, real: number, size: number) {
  const { line, letters, effect, start, hits } = stage
  const frame = floor((real - start) * FRAMES)
  const now = frame / FRAMES
  const time = start + now
  const { loud, nth, past } = heard(hits, time, 0.2)
  const turned = nth % 2 ? 1 : -1
  const flick = frame % 2 ? 1 : -1
  let [x, y, turn, wide, tall, dash] = [0, 0, 0, 1, 1, 0]
  if (way === 'up') {
    const land = past > 0.12 && past < 0.24
    y = -0.35 * loud
    tall = land ? 0.88 : 1 + 0.14 * loud
    wide = land ? 1.06 : 1 - 0.05 * loud
    turn = 2 * loud * turned
  }
  if (way === 'down') [tall, wide, y, dash] = [1 - 0.2 * loud, 1 + 0.08 * loud, 0.12 * loud, loud]
  if (way === 'grow') [tall, wide, dash] = [1 + (effect === 'clap' ? 0.14 : 0.2) * loud, 1 + (effect === 'clap' ? 0.14 : 0.2) * loud, loud]
  if (way === 'tall') {
    const shout = effect === 'scream'
    tall = 1 + 0.5 * loud
    wide = 1 - 0.04 * loud
    turn = shout ? 2 * loud * flick : 0
    dash = shout ? loud : 0
  }
  if (way === 'wide') [wide, tall] = [1 + 0.18 * loud, 1 - 0.16 * loud]
  if (way === 'wave') {
    turn = 4 * sin(2 * PI * now * 0.7) * loud
    y = 0.1 * sin(4 * PI * now * 0.7) * loud
  }
  if (way === 'swing') {
    turn = effect === 'alarm' ? 6 * flick * loud : 9 * spring(past, 1.6, 1.6)
    dash = effect === 'alarm' ? loud : max(0, 1 - past)
  }
  if (way === 'buzz') [x, turn, dash] = [0.09 * flick * loud, 2 * flick * loud, loud]
  if (way === 'side') [turn, dash] = [7 * loud * turned, 0.6 * loud]
  put(line, x * size, y * size, turn * size, 1 + (wide - 1) * size, 1 + (tall - 1) * size)
  letters.forEach((letter, index) => {
    const on = way === 'up' ? loud * ((index + nth) % 2 ? 1 : 0.3) : 0
    const tilt = loud > 0.1 ? ((floor(now * 6) + index) % 2 ? 4 : -4) : 0
    put(letter, 0, -0.2 * on * size, tilt * size)
  })
  dashes(stage, min(1, dash))
}
// 이름표
function wayByTag(stage: Stage, way: Way, time: number, size: number) {
  const { line, effect, start, hits } = stage
  const now = time - start
  const { loud, nth, past } = heard(hits, time, 0.24)
  const turned = nth % 2 ? 1 : -1
  let [x, y, turn, wide, tall, origin] = [0, 0, 0, 1, 1, '50% 50%']
  if (way === 'up') [y, turn] = [-0.45 * loud, 6 * loud * turned]
  if (way === 'down') wide = tall = 1 - 0.15 * loud // 초인종 단추처럼 눌린다
  if (way === 'grow') wide = tall = 1 + (effect === 'clap' ? 0.18 : 0.24) * loud
  if (way === 'tall') {
    y = -0.3 * loud
    wide = tall = 1 + 0.2 * loud
    turn = effect === 'scream' ? 4 * sin(now * 38) * loud : 0
  }
  if (way === 'wide') wide = 1 + 0.22 * loud
  if (way === 'wave') {
    turn = 7 * sin(2 * PI * now * 0.55) * loud
    y = 0.16 * cos(2 * PI * now * 0.55) * loud
    x = 0.2 * sin(2 * PI * now * 0.28) * loud
  }
  if (way === 'swing') [origin, turn] = ['50% -90%', effect === 'alarm' ? 10 * sin(now * 26) * loud : 17 * spring(past, 1.3, 2)]
  if (way === 'buzz') x = 0.07 * sin(now * 56) * loud
  if (way === 'side') [origin, turn] = ['0 50%', 9 * loud * turned]
  line.style.transformOrigin = origin
  put(line, x * size, y * size, turn * size, 1 + (wide - 1) * size, 1 + (tall - 1) * size)
  const held = (['grow', 'tall', 'buzz', 'wide'].includes(way) && effect !== 'clap') || effect === 'alarm'
  const born: number[] = []
  if (held) for (const one of hits) for (let at = one.peak; at <= max(one.peak, one.fade); at += 0.5) born.push(at)
  else if (way !== 'wave' || effect === 'shut') born.push(...hits.map((one) => one.peak))
  ripples(stage, time, size, born)
}

// 소리마다 이름대로 움직이게 따로 만든 것. 한 번 나고 마는 소리는 위의 움직임이 0.3초 만에 끝나 서로 구별되지 않는다.
// past는 소리 난 때부터 지난 초, box는 움직일 것(boxed면 상자, 아니면 말), widen은 넓어진 만큼 괄호를 민다
type Own = { stage: Stage; line: HTMLElement; letters: HTMLElement[]; hits: Hit[]; time: number; now: number; past: number; size: number; boxed: boolean; box: HTMLElement; widen: (share: number) => void }
const OWN: Record<string, (own: Own) => void> = {
  // 한 글자씩 바닥에 떨어져 기운 채로 남는다
  'shatter.down': ({ letters, past, size, boxed }) => letters.forEach((letter, index) => {
    const after = past - index * 0.12
    const fall = after < 0 ? 0 : after < 0.18 ? (after / 0.18) ** 2 : 1 - 0.35 * hump((after - 0.18) / 0.22)
    put(letter, 0, (boxed ? 0.2 : 0.55) * fall * size, (index % 2 ? -1 : 1) * (boxed ? 8 : 12) * fall * size)
  }),
  // 금이 간 채로 떨린다
  'shatter.buzz': ({ line, past, now, size }) => {
    tear(line, ease(past / 0.08), 0)
    const left = fading(past, 1.4) * size
    put(line, 0.06 * sin(now * 50) * left, 0, 2.5 * sin(now * 43) * left)
  },
  'burst.grow': ({ box, past, size, widen }) => {
    const share = 0.7 * (ease((past + 0.1) / 0.1) - ease((past - 0.25) / 0.8)) * size
    put(box, 0, 0, 0, 1 + share)
    widen(share)
  },
  'burst.buzz': ({ line, past, now, size }) => {
    const left = fading(past, 1.3) * size
    put(line, 0.14 * sin(now * 52) * left, 0.06 * sin(now * 41) * left, 8 * sin(now * 47) * left, 1 + 0.2 * left)
  },
  // 점점 빠르게 떨어져 그대로 멎는다. 눌리거나 늘어나거나 튀지 않는다
  'thud.drop': ({ box, past, size }) => put(box, 0, -1.1 * (1 - part((past + 0.2) / 0.2) ** 2) * size),
  // 떨어져서 두 번 튄다
  'thud.down': ({ box, past, size }) => put(box, 0, (-1.3 * (1 - min(1, (past + 0.2) / 0.2) ** 2) - 0.6 * hump(past / 0.4) - 0.28 * hump((past - 0.4) / 0.28)) * size),
  // 한 번 난 소리라 크게 한 번만 흔들리고 멎는다
  'thud.buzz': ({ line, past, size }) => {
    const share = past / 0.5
    const shake = share > 0 && share < 1 ? sin(2 * PI * share) * (1 - 0.45 * share) : 0
    put(line, 0.3 * shake * size, -0.45 * hump(share / 0.5) * size, 15 * shake * size, 1 + 0.18 * hump(share) * size)
  },
  // 왼쪽을 축으로 크게 흔들리다 멎는다
  'door.side': ({ box, past, size }) => {
    box.style.transformOrigin = '0 50%'
    put(box, 0, 0, 20 * spring(past, 1.6, 1.3) * size)
  },
  'door.buzz': ({ line, past, now, size }) => {
    const left = fading(past, 1) * size
    put(line, 0.28 * sin(now * 54) * left, 0, 7 * sin(now * 47) * left)
  },
  'bell.buzz': ({ line, past, now, size }) => {
    const left = fading(past, 2.2) * size
    put(line, 0.2 * sin(now * 54) * left, 0, 7 * sin(now * 47) * left)
  },
  'bell.grow': ({ box, past, size, widen }) => {
    const share = 0.6 * (ease((past + 0.1) / 0.1) - ease(past / 1.6)) * size
    put(box, 0, 0, 0, 1 + share)
    widen(share)
  },
  'knock.buzz': ({ line, past, now, size }) => {
    const left = fading(past, 0.3) * size
    put(line, 0.2 * sin(now * 54) * left, 0, 7 * sin(now * 47) * left)
  },
  // 흐느낄 때마다 들썩이며 떤다
  'sad.buzz': ({ hits, time, now, size, box }) => {
    const loud = heard(hits, time, 0.5).loud * size
    put(box, 0.2 * sin(now * 40) * loud, -0.34 * abs(sin(now * 9)) * loud)
  },
  'sad.side': ({ hits, time, size, box }) => {
    box.style.transformOrigin = '0 50%'
    put(box, 0, 0, 16 * heard(hits, time, 0.6).loud * size)
  },
  // 벌어졌다가 박수 소리에 딱 붙는다
  'clap.wide': ({ stage, letters, hits, box, time, size, boxed, widen }) => {
    const next = hits.find((one) => one.peak > time)
    const from = hits.findLast((one) => one.peak <= time)?.peak ?? stage.start
    const apart = next ? sin(PI * min(1, (time - from) / (next.peak - from)) ** 1.6) * size : 0
    if (boxed) return put(box, 0, 0, 0, 1 + 0.22 * apart, 1)
    letters.forEach((letter, index) => put(letter, (index - (letters.length - 1) / 2) * 0.55 * apart))
    widen(0.28 * apart)
  },
  'clap.side': ({ box, hits, time, size }) => {
    const { loud, nth } = heard(hits, time, 0.4)
    const way = nth % 2 ? 1 : -1
    put(box, way * 0.22 * loud * size, 0, way * 16 * loud * size)
  },
  'breath.up': ({ hits, time, box, size }) => put(box, 0, -0.5 * heard(hits, time, 0.7).loud * size),
  // 한 번 폴짝 뛰고 사뿐히 앉는다
  'meow.up': ({ box, past, size }) => {
    const up = hump((past + 0.12) / 0.55) * size
    const land = hump((past - 0.43) / 0.25) * size
    box.style.transformOrigin = '50% 100%'
    put(box, 0, -0.75 * up, -6 * up, 1 + 0.12 * land, 1 - 0.22 * land)
  },
  // 꼬리를 흔들듯 울고 난 뒤에도 천천히 살랑인다
  'meow.wave': ({ letters, box, past, size, boxed }) => {
    const left = fading(past, 2.4) * size
    if (boxed) return put(box, 0, 0, 7 * sin(past * 7) * left)
    letters.forEach((letter, index) => put(letter, 0, -0.26 * sin(past * 7 - index * 0.9) * left, 14 * cos(past * 7 - index * 0.9) * left))
  },
  // 물에 뜬 것이 천천히 떠올랐다 가라앉는다
  'flow.up': ({ box, now, size }) => put(box, 0, -0.22 * (1 - cos((now * 2 * PI) / 2.6)) * size, 4 * sin((now * 2 * PI) / 2.6) * size),
}

// 둘레에 그릴 것의 수. CaptionLine이 미리 그려 둔다
export const marksOf = ({ move }: LineLook) => (move === 'toon' ? 10 : move === 'tag' ? 3 : 0)

// 이 줄을 그리는 함수. effect는 짧은 줄이라 바뀌었을 수 있는 움직임이고, 고른 움직임은 원래 소리(source)의 것을 쓴다
export function painterOf(line: HTMLElement, cue: Cue, effect: Effect | undefined, source: Effect | undefined, look: LineLook): (now: number) => void {
  const { move, how, amp, colored } = look
  const amount = { amp, colored }
  if (!effect || !source) return (now) => paintBeats(line, cue, undefined, now, amount)
  if (move === 'basic' && !how) return (now) => paintWord(line, cue, effect, now, amount)

  const boxed = move === 'toon' || move === 'tag'
  const heardHits = hitsOf(cue, how ? source : effect)
  const hits = how && how !== 'wave' ? again(heardHits) : heardHits
  const slow: Hit[] = []
  for (const one of hits) if (!slow.length || one.peak - slow.at(-1)!.peak >= 0.4) slow.push(one)
  const stage: Stage = {
    line, cue, hits, slow, amount,
    effect: how ? source : effect,
    word: line.querySelector<HTMLElement>('.moving-word')!,
    letters: [...line.querySelectorAll<HTMLElement>('.moving-letter')],
    marks: [...line.querySelectorAll<HTMLElement>('.mark')],
    start: cue.startMs / 1000,
  }
  if (!how) return (now) => STYLES[move as Exclude<Preset, 'basic'>](stage, now / 1000, amp * min(1.2, cue.force ?? 1))

  const own = OWN[`${soundOf(source)}.${how}`]
  return (now) => {
    const time = now / 1000
    const size = boxed || move === 'show' ? amp : amp * 0.8 // 예능이 아니면 고른 움직임을 조금 작게 한다
    if (source === 'siren') { // 색이 글자를 지나가므로 줄 전체만 움직인다
      plain(stage, time)
      if (how !== 'light') wayByTag(move === 'tag' ? stage : { ...stage, marks: [] }, how, time, amp)
    } else if (own) {
      const at = hits.findLast((one) => one.peak <= time) ?? hits[0]
      own({
        stage, line, hits, time, boxed, letters: stage.letters, now: time - stage.start, past: time - at.peak, size: amp, box: boxed ? line : stage.word,
        widen: (share) => { if (!boxed) pushBy(stage, share) },
      })
    } else if (how === 'light') {
      const light = glow(stage, time, 0.6)
      for (const letter of stage.letters) letter.style.opacity = String(1 - 0.5 * (1 - light) * size)
    } else if (move === 'toon') wayByToon(stage, how, time, amp)
    else if (move === 'tag') wayByTag(stage, how, time, amp)
    else wayByLetter(stage, how, time, size, move === 'show')
  }
}
