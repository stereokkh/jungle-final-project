import { SOUND_COLOR, TINT } from './motion'
import type { Cue, Effect } from './types'

// 자막 옵션. 프리셋 여섯 가지와, 그 부분을 섞은 커스텀, 소리마다 바꾼 것을 다룬다.
// 저장은 a11y/support.tsx가 다른 자막 설정과 함께 이 기기에만 한다. 움직임은 lookMotion.ts, 모양은 styles/caption-look.css에 있다.

export type Preset = 'basic' | 'show' | 'film' | 'toon' | 'tag' | 'neon'
type Back = 'basic' | 'none' | 'toon' | 'tag' | 'neon'
// 스타일의 네 부분. 부분마다 어느 프리셋의 것인지 적는다
export type Mix = { color: Preset; face: Preset; back: Back; move: Preset }
export type Amp = 1 | 0.5 | 0 // 많이, 조금, 끄기
export type Way = 'up' | 'down' | 'side' | 'swing' | 'wave' | 'grow' | 'tall' | 'wide' | 'buzz' | 'light' | 'drop' | 'none'
export type SoundId =
  | 'laugh' | 'sad' | 'scream' | 'breath' | 'clap' | 'crowd' | 'cheer' | 'whistle' | 'knock' | 'door' | 'doorbell' | 'phone'
  | 'alarm' | 'bell' | 'siren' | 'honk' | 'burst' | 'shatter' | 'thud' | 'bark' | 'meow' | 'fire' | 'flow'
// 소리 하나에 바꾼 것. how가 비어 있으면 스타일의 움직임을 쓴다. hue와 light는 -1~1이다
export type SoundLook = { show: boolean; how: Way | ''; amp: 1 | 0.5; hue: number; light: number }

export type CaptionLook = {
  style: Preset | 'mix'
  mix: Mix | null // 커스텀을 한 번도 고르지 않았으면 null
  amp: Amp // 모든 소리의 세기
  music: boolean
  fly: boolean // 화면에서 튀어나오는 글자
  sounds: Partial<Record<SoundId, SoundLook>>
}

export const PRESETS: { id: Preset; name: string; note: string }[] = [
  { id: 'basic', name: '기본', note: '처음 값' },
  { id: 'show', name: '예능', note: '글자가 하나씩 팡팡 튐' },
  { id: 'film', name: '영화', note: '작게 움직이고 천천히 잦아듦' },
  { id: 'toon', name: '만화', note: '말풍선이 끊어지듯 움직임' },
  { id: 'tag', name: '이름표', note: '이름표가 통째로 움직임' },
  { id: 'neon', name: '네온', note: '작게 움직이고 빛이 켜짐' },
]

export const styleNameOf = ({ style }: CaptionLook) => PRESETS.find(({ id }) => id === style)?.name ?? '커스텀'

// 프리셋을 네 부분으로 나눈 것
const PARTS_OF: Record<Preset, Mix> = {
  basic: { color: 'basic', face: 'basic', back: 'basic', move: 'basic' },
  show: { color: 'show', face: 'show', back: 'none', move: 'show' },
  film: { color: 'film', face: 'film', back: 'none', move: 'film' },
  toon: { color: 'toon', face: 'toon', back: 'toon', move: 'toon' },
  tag: { color: 'tag', face: 'toon', back: 'tag', move: 'tag' },
  neon: { color: 'neon', face: 'neon', back: 'neon', move: 'neon' },
}
// 커스텀에서 고르는 칸. 프리셋끼리 같거나 비슷한 것은 한 칸으로 합쳤다
type Choices<T> = { value: T; label: string }[]
export const MIX_PARTS: { part: keyof Mix; name: string; choices: Choices<Preset | Back> }[] = [
  { part: 'color', name: '색', choices: [{ value: 'basic', label: '기본, 이름표' }, { value: 'show', label: '예능' }, { value: 'film', label: '영화 (한 가지 색)' }, { value: 'toon', label: '만화' }, { value: 'neon', label: '네온' }] },
  { part: 'face', name: '글자', choices: [{ value: 'basic', label: '기본: 보통' }, { value: 'show', label: '예능: 크고 굵은 테두리' }, { value: 'film', label: '영화: 작고 은은하게' }, { value: 'toon', label: '만화, 이름표: 굵게' }, { value: 'neon', label: '네온: 빛남' }] },
  { part: 'back', name: '바탕', choices: [{ value: 'basic', label: '기본: 검은 상자' }, { value: 'none', label: '예능, 영화: 없음' }, { value: 'toon', label: '만화: 말풍선' }, { value: 'tag', label: '이름표: 색 상자' }, { value: 'neon', label: '네온: 빛나는 상자' }] },
  { part: 'move', name: '움직임', choices: PRESETS.map(({ id, name }) => ({ value: id, label: name })) },
]
// 커스텀은 그때 고른 프리셋에서 시작한다. 이름표의 색은 고르는 칸이 기본과 하나다
export const mixFrom = (style: Preset): Mix => ({ ...PARTS_OF[style], color: style === 'tag' ? 'basic' : style })

const LAUGH = [[160, 260, 1], [340, 420, 1], [520, 600, 0.9], [720, 840, 0.7], [960, 1040, 0.8], [1120, 1180, 0.6], [1280, 1340, 0.5], [1540, 1660, 0.5]] satisfies [number, number, number][]
// 고를 수 있는 소리와 본보기. effects는 이 이름으로 묶은 움직임이다
export const SOUNDS: { id: SoundId; name: string; effects: Effect[]; sample: Cue }[] = [
  sound('laugh', '웃음', ['laugh'], '웃음소리', 2400, { swell: LAUGH }),
  sound('sad', '울음', ['sad'], '흐느끼는 소리', 3600, { swell: [[460, 1460, 0.9], [1900, 2280, 0.5], [2500, 3000, 1]] }),
  sound('scream', '비명', ['scream'], '비명', 1600),
  sound('breath', '숨소리', ['breath'], '숨소리', 2650, { swell: [[100, 880, 0.7], [1240, 1840, 1]] }),
  sound('clap', '박수', ['clap'], '박수 소리', 3000, { beats: [300, 870, 1570, 2140] }),
  sound('crowd', '환호', ['crowd'], '환호 소리', 3000),
  sound('cheer', '감탄', ['cheer'], '감탄', 2000),
  sound('whistle', '휘파람', ['whistle'], '휘파람 소리', 3000),
  sound('knock', '노크', ['knock'], '노크 소리', 1500, { beats: [250, 580, 930] }),
  sound('door', '문', ['rattle', 'open', 'shut', 'slam'], '문소리', 2200, { beats: [300, 1100] }),
  sound('doorbell', '초인종', ['doorbell'], '띵동', 2200),
  sound('phone', '전화', ['phone'], '전화 소리', 3600),
  sound('alarm', '알람', ['alarm', 'beep'], '알람 소리', 2800),
  sound('bell', '띵', ['bell', 'ring'], '띵', 2600),
  sound('siren', '사이렌', ['siren'], '사이렌 소리', 4000),
  sound('honk', '경적', ['honk', 'blow'], '경적 소리', 2300, { spans: [[150, 450], [650, 1750]] }),
  sound('burst', '폭발', ['burst'], '폭발음', 1900),
  sound('shatter', '깨짐', ['shatter'], '깨지는 소리', 2600, { beats: [400] }),
  sound('thud', '쿵', ['thud', 'hit'], '쿵 소리', 1700),
  sound('bark', '개', ['bark'], '개\u00a0짖는 소리', 2600, { spans: [[150, 350], [600, 800], [1700, 1900], [2150, 2350]] }),
  sound('meow', '고양이', ['meow'], '고양이 소리', 2300, { spans: [[200, 1700]] }),
  sound('fire', '불', ['fire'], '불타는 소리', 4000, { beats: [720, 1920, 2850] }),
  sound('flow', '물', ['flow'], '물소리', 4000),
]
function sound(id: SoundId, name: string, effects: Effect[], text: string, endMs: number, timing: Partial<Cue> = {}) {
  const words = text.split(' ').map((word, index, all) => ({
    text: `${index ? '' : '['}${word}${index === all.length - 1 ? ']' : ''}`, startMs: 0, endMs, ...(index === 0 && { effect: effects[0] }),
  }))
  return { id, name, effects, sample: { id: 1, startMs: 0, endMs, cueType: 'sfx', text: `[${text.replaceAll('\u00a0', ' ')}]`, speaker: null, words, ...timing } satisfies Cue as Cue }
}
export const soundOf = (effect: Effect | undefined) => SOUNDS.find(({ effects }) => effect && effects.includes(effect))?.id
export const effectOf = (cue: Cue) => cue.words?.find((word) => word.effect)?.effect

// 어느 소리에나 쓸 수 있는 움직임
export const WAYS: Choices<Way> = [
  { value: 'up', label: '위로 튀기' }, { value: 'down', label: '아래로 찍기' }, { value: 'side', label: '좌우로 까딱' }, { value: 'swing', label: '매달려 흔들리기' },
  { value: 'wave', label: '물결치기' }, { value: 'grow', label: '커지기' }, { value: 'tall', label: '위로 늘어나기' }, { value: 'wide', label: '옆으로 늘어나기' },
  { value: 'buzz', label: '부르르 떨기' }, { value: 'light', label: '밝기만 바뀌기' },
]
// 소리마다 어울리는 움직임과 그 소리에 맞춘 이름. 먼저 보여 주고, 나머지는 [다른 움직임도 보기]를 눌러야 나온다
export const FIT: Record<SoundId, Choices<Way>> = {
  laugh: [{ value: 'buzz', label: '키득키득 떨기' }, { value: 'grow', label: '빵 터지듯 커지기' }],
  sad: [{ value: 'buzz', label: '훌쩍이며 떨기' }, { value: 'side', label: '고개 떨구듯 기울기' }, { value: 'light', label: '눈앞이 흐려지기' }],
  scream: [{ value: 'grow', label: '확 커지기' }, { value: 'buzz', label: '부르르 떨기' }],
  breath: [{ value: 'grow', label: '부풀었다 꺼지기' }, { value: 'up', label: '숨 따라 떠오르기' }],
  clap: [{ value: 'wide', label: '손뼉처럼 벌렸다 모으기' }, { value: 'up', label: '짝 할 때 튀기' }, { value: 'side', label: '좌우로 짝짝' }],
  crowd: [{ value: 'wave', label: '파도타기' }, { value: 'buzz', label: '들끓듯 떨기' }],
  cheer: [{ value: 'tall', label: '입 벌리듯 늘어나기' }, { value: 'up', label: '깜짝 튀기' }],
  whistle: [{ value: 'wide', label: '길게 늘어나기' }, { value: 'grow', label: '소리 따라 커지기' }],
  knock: [{ value: 'buzz', label: '두드린 자리 울리기' }, { value: 'side', label: '똑똑 까딱이기' }],
  door: [{ value: 'side', label: '삐걱 흔들리기' }, { value: 'buzz', label: '덜컹 떨기' }],
  doorbell: [{ value: 'swing', label: '종처럼 흔들리기' }, { value: 'grow', label: '울릴 때 커지기' }],
  phone: [{ value: 'swing', label: '벨처럼 흔들리기' }, { value: 'grow', label: '울릴 때 커지기' }],
  alarm: [{ value: 'buzz', label: '요란하게 떨기' }, { value: 'grow', label: '울릴 때 커지기' }],
  bell: [{ value: 'buzz', label: '울림처럼 떨기' }, { value: 'grow', label: '울릴 때 커지기' }],
  siren: [{ value: 'grow', label: '울릴 때 커지기' }, { value: 'light', label: '경광등처럼 밝아지기' }],
  honk: [{ value: 'buzz', label: '빵 하고 떨기' }, { value: 'wide', label: '옆으로 뻗기' }],
  burst: [{ value: 'grow', label: '확 부풀기' }, { value: 'buzz', label: '터지며 떨기' }],
  shatter: [{ value: 'down', label: '바닥에 떨어지기' }, { value: 'buzz', label: '금 간 채 떨기' }],
  thud: [{ value: 'drop', label: '그냥 떨어지기' }, { value: 'down', label: '떨어져 튀기' }, { value: 'buzz', label: '크게 한 번 흔들리기' }],
  bark: [{ value: 'up', label: '짖을 때 튀기' }, { value: 'grow', label: '멍 하고 커지기' }],
  meow: [{ value: 'up', label: '냥 하고 폴짝' }, { value: 'wave', label: '꼬리처럼 살랑이기' }],
  fire: [{ value: 'wave', label: '일렁이기' }, { value: 'light', label: '불빛처럼 밝아지기' }],
  flow: [{ value: 'up', label: '둥실 떠오르기' }, { value: 'side', label: '좌우로 출렁이기' }],
}

export const FIRST_LOOK: CaptionLook = { style: 'basic', mix: null, amp: 1, music: true, fly: true, sounds: {} }
const FIRST_SOUND: SoundLook = { show: true, how: '', amp: 1, hue: 0, light: 0 }
export const soundLookOf = (look: CaptionLook, id: SoundId | undefined): SoundLook => (id && look.sounds[id]) || FIRST_SOUND
// 처음 값과 같아진 소리는 지운다. 그래야 바꾼 소리만 센다
export function withSound(look: CaptionLook, id: SoundId, changes: Partial<SoundLook> | null): CaptionLook {
  const { [id]: old, ...sounds } = look.sounds
  const next = { ...FIRST_SOUND, ...old, ...changes }
  const same = !changes || (Object.keys(FIRST_SOUND) as (keyof SoundLook)[]).every((name) => next[name] === FIRST_SOUND[name])
  return { ...look, sounds: same ? sounds : { ...sounds, [id]: next } }
}

// 저장된 값을 읽는다. 모르는 값은 그 칸만 처음 값으로 둔다. 예전에 저장한 값이 화면을 깨뜨리지 않게 하려는 것이다
export function readLook(saved: unknown): CaptionLook {
  const from = objectOf(saved)
  const pick = <T>(value: unknown, allowed: readonly T[], first: T) => (allowed.includes(value as T) ? (value as T) : first)
  const mix = objectOf(from.mix)
  const whole = MIX_PARTS.every(({ part, choices }) => choices.some(({ value }) => value === mix[part]))
  const ratio = (value: unknown) => (typeof value === 'number' && Math.abs(value) <= 1 ? value : 0)
  let look: CaptionLook = {
    style: from.style === 'mix' && whole ? 'mix' : pick(from.style, PRESETS.map(({ id }) => id), 'basic'),
    mix: whole ? { color: mix.color, face: mix.face, back: mix.back, move: mix.move } as Mix : null,
    amp: pick<Amp>(from.amp, [1, 0.5, 0], 1),
    music: from.music !== false,
    fly: from.fly !== false,
    sounds: {},
  }
  const sounds = objectOf(from.sounds)
  for (const { id } of SOUNDS) {
    const one = objectOf(sounds[id])
    look = withSound(look, id, {
      show: one.show !== false,
      how: pick<Way | ''>(one.how, ['', 'none', ...[...FIT[id], ...WAYS].map(({ value }) => value)], ''),
      amp: pick<1 | 0.5>(one.amp, [1, 0.5], 1),
      hue: ratio(one.hue),
      light: ratio(one.light),
    })
  }
  return look
}
const objectOf = (value: unknown) => (typeof value === 'object' && value !== null ? value : {}) as Record<string, unknown>

// 화면에 낼 줄. 숨긴 소리와 음악을 빼고, 튀어나오는 글자를 껐으면 자막 안에서만 움직이게 그 자리를 지운다
export function shownCues(cues: Cue[], look: CaptionLook): Cue[] {
  const kept = cues.filter((cue) => (cue.cueType === 'bgm' ? look.music : cue.cueType !== 'sfx' || soundLookOf(look, soundOf(effectOf(cue))).show))
  return look.fly ? kept : kept.map((cue) => (cue.words?.some((word) => word.fly) ? { ...cue, words: cue.words.map(({ fly, ...word }) => word) } : cue))
}
// 위의 결과가 달라지는 설정만 모은 것. 색이나 움직임을 바꿀 때 줄을 다시 만들지 않으려고 쓴다
export const shownKey = (look: CaptionLook) => [look.music, look.fly, ...SOUNDS.filter(({ id }) => !soundLookOf(look, id).show).map(({ id }) => id)].join()

// ── 색 ──
const group = (joy: string, warn: string, call: string, wood: string): Partial<Record<Effect, string>> => ({
  laugh: joy, clap: joy, crowd: joy, cheer: joy, honk: warn, alarm: warn, beep: warn, blow: warn, phone: call, doorbell: call, bell: call, ring: call,
  knock: wood, open: wood, shut: wood, rattle: wood, slam: wood, thud: wood, hit: wood,
})
// 스타일의 소리별 색. base는 따로 정하지 않은 소리의 색이다. 영화는 한 가지 색만 쓴다
const COLORS: Record<Preset, { base: string; tint: Partial<Record<Effect, string>> }> = {
  basic: { base: SOUND_COLOR, tint: TINT },
  show: { base: '#6fd0ff', tint: { ...group('#ffe03b', '#ff9a2e', '#5fe08a', '#ffb870'), fire: '#ff6b5e', burst: '#ff6b5e', flow: '#6fb4ff', sad: '#8fa6ff', scream: '#d08cff', bark: '#ffc4a3', meow: '#ffc4a3', shatter: '#d9f1ff', breath: '#e2e6ee', whistle: '#8ff0d2' } },
  film: { base: '#e4dccb', tint: {} },
  toon: { base: '#111111', tint: { ...group('#8a5200', '#a83c00', '#0b6b34', '#74431a'), fire: '#b3201b', burst: '#b3201b', flow: '#1d4fc4', sad: '#3f3fb5', scream: '#6b34a3', bark: '#96421c', meow: '#96421c', shatter: '#1f5f86', breath: '#4d5562', whistle: '#0d6a5a' } },
  tag: { base: SOUND_COLOR, tint: { ...TINT, fire: '#ff8d85', burst: '#ff8d85', flow: '#8fb0ff', sad: '#a3a8ff', scream: '#c3aef7' } },
  neon: { base: '#7ff3ff', tint: { ...group('#ffe94d', '#ff9d3d', '#5dffa0', '#ffc58a'), fire: '#ff7070', burst: '#ff7070', flow: '#6fb7ff', sad: '#9aa5ff', scream: '#d28bff', bark: '#ffb8a0', meow: '#ffb8a0', shatter: '#d6f4ff', breath: '#d5dbea', whistle: '#7dffe0' } },
}
// 대비를 잴 때의 바탕색. 바탕이 없으면 글자의 검은 테두리나 그림자를, 색 상자면 그 위의 검은 글자를 기준으로 한다
const GROUND: Record<Back, string> = { basic: '#1f1f1f', none: '#000000', toon: '#fff2b3', tag: '#111111', neon: '#1a1a22' }
const HUE = 18 // 색감을 끝까지 옮겼을 때 도는 각도. 빨강은 빨강으로 남을 만큼만 바뀐다
const LIGHT = 0.22

type Hsl = [number, number, number]
const { max, min, abs } = Math
const rgbOf = (color: string) => [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16) / 255)
function hslOf(color: string): Hsl {
  const [r, g, b] = rgbOf(color)
  const high = max(r, g, b)
  const gap = high - min(r, g, b)
  const light = high - gap / 2
  if (!gap) return [0, 0, light]
  const turn = high === r ? ((g - b) / gap + 6) % 6 : high === g ? (b - r) / gap + 2 : (r - g) / gap + 4
  return [60 * turn, gap / (1 - abs(2 * light - 1)), light]
}
function hexOf([hue, rich, light]: Hsl) {
  const amount = rich * min(light, 1 - light)
  const channel = (from: number) => {
    const at = (from + hue / 30) % 12
    return Math.round(max(0, min(1, light - amount * max(-1, min(at - 3, 9 - at, 1)))) * 255).toString(16).padStart(2, '0')
  }
  return `#${channel(0)}${channel(8)}${channel(4)}`
}
// WCAG의 밝기와 대비
function brightness(color: string) {
  const [r, g, b] = rgbOf(color).map((value) => (value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
export function contrast(one: string, other: string) {
  const [a, b] = [brightness(one), brightness(other)]
  return (max(a, b) + 0.05) / (min(a, b) + 0.05)
}
// 바탕과의 대비가 need가 될 때까지 밝기만 옮긴다
function readable([hue, rich, light]: Hsl, ground: string, need = 4.5) {
  const step = brightness(ground) > 0.3 ? -0.01 : 0.01
  for (let tries = 0; tries < 90 && contrast(hexOf([hue, rich, light]), ground) < need; tries++) light = max(0.05, min(0.97, light + step))
  return hexOf([hue, rich, light])
}
// 원래 색에서 색감과 밝기를 조금 옮긴 색. 옮기지 않았으면 정해 둔 색 그대로다
function shade(color: string, { hue, light }: { hue: number; light: number }, ground: string) {
  if (!hue && !light) return color
  const [from, rich, bright] = hslOf(color)
  return readable([(from + hue * HUE + 360) % 360, rich, max(0.12, min(0.93, bright + light * LIGHT))], ground)
}

// ── 줄 하나의 모양 ──
export type LineLook = Mix & {
  how: Way | ''
  amp: Amp
  colored: boolean
  tone: string | undefined // 효과음의 색. 대사와 고대비에는 없다
  siren?: [string, string] // 바꾼 빨강과 파랑
}
export const partsOf = (look: CaptionLook) => (look.style === 'mix' && look.mix ? look.mix : PARTS_OF[look.style === 'mix' ? 'basic' : look.style])

// 이 줄을 어떻게 그릴지. 고대비에서는 사용자가 고른 자막 색과 바탕만 쓰므로 기본 스타일로 그린다
export function lineLookOf(look: CaptionLook, cue: Cue, highContrast: boolean): LineLook {
  const parts = highContrast ? PARTS_OF.basic : partsOf(look)
  // 대사는 자막 글자색을 그대로 쓴다. 음악 줄도 기본에서는 그렇고, 다른 스타일에서는 그 스타일의 효과음 색을 쓴다
  if (cue.cueType === 'dialogue' || (cue.cueType === 'bgm' && parts === PARTS_OF.basic)) return { ...parts, how: '', amp: look.amp, colored: !highContrast, tone: undefined }
  const effect = effectOf(cue)
  const { how, amp, hue, light } = soundLookOf(look, soundOf(effect))
  const line: LineLook = { ...parts, how, amp: how === 'none' ? 0 : (min(look.amp, amp) as Amp), colored: !highContrast, tone: undefined }
  if (highContrast) return line
  const ground = GROUND[parts.back]
  const moved = hue !== 0 || light !== 0
  const preset = look.style !== 'mix'
  const { base, tint } = COLORS[parts.color === 'basic' && parts.back === 'tag' ? 'tag' : parts.color] // 기본과 이름표는 색 칸이 하나라 색 상자에서는 이름표의 색을 쓴다
  // 한 가지 색뿐인 영화 프리셋도 색을 만진 소리는 기본의 색에서 시작한다
  const plain = (effect && (tint[effect] ?? (moved && preset ? TINT[effect] : undefined))) ?? base
  // 섞은 색이 바탕에 묻힐 때만 밝기를 맞춘다. 만화의 색은 밝은 말풍선에 맞춘 어두운 색이라 다른 바탕에서는 더 밝힌다
  const need = parts.color === 'toon' && parts.back !== 'toon' ? 7.5 : 4.5
  const fit = preset || contrast(plain, ground) >= need ? plain : readable(hslOf(plain), ground, need)
  line.tone = effect === 'siren' ? fit : shade(fit, { hue, light }, ground) // 사이렌은 아래의 두 색을 옮긴다
  if (effect === 'siren' && (moved || parts.back === 'toon')) {
    const [red, blue] = parts.back === 'toon' ? ['#c4161c', '#1457b8'] : ['#ff5050', '#4da3ff']
    line.siren = [shade(red, { hue, light }, ground), shade(blue, { hue, light }, ground)]
  }
  return line
}
// 줄에 붙이는 이름과 색
export const lookClass = ({ face, back, move }: LineLook) => `face-${face} back-${back} move-${move}`
export const lookStyle = ({ tone, siren }: LineLook) => ({ color: tone, '--tone': tone, ...(siren && { '--siren-red': siren[0], '--siren-blue': siren[1] }) })

// 색 막대의 바탕. 막대를 옮기면 나올 색 다섯 개다
export function swatches(look: CaptionLook, id: SoundId, name: 'hue' | 'light') {
  const { sample } = SOUNDS.find((one) => one.id === id)!
  return [-1, -0.5, 0, 0.5, 1].map((value) => {
    const line = lineLookOf(withSound(look, id, { [name]: value }), sample, false)
    return (id === 'siren' && (line.siren?.[0] ?? '#ff5050')) || line.tone!
  })
}
