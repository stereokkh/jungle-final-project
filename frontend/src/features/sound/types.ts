// 소리 자막 한 줄. 이름은 docs/interfaces/sound-caption.md(I3)를 따르고, 화면이 쓰는 것만 적었다.
export type Effect =
  | 'slam' | 'hit' | 'ring' | 'shatter' | 'scream' | 'far' | 'fear' | 'sad'
  | 'laugh' | 'clap' | 'cheer' | 'crowd' | 'whistle' | 'breath'
  | 'siren' | 'phone' | 'alarm' | 'doorbell' | 'bell' | 'beep' | 'blow' | 'honk'
  | 'knock' | 'open' | 'shut' | 'rattle' | 'thud' | 'burst'
  | 'bark' | 'meow' | 'fire' | 'flow'

export type Fly = {
  text: string
  x: number // 영상 화면 전체를 1로 본 자리
  y: number
  to?: { x: number; y: number } // 떨어지는 글자가 닿을 자리
  path?: [number, number, number][] // [startMs 뒤 ms, x, y]
  startMs?: number
  lastMs?: number
}

// 음악이 흐르는 동안 구석에 띄울 막대. stepMs마다 숫자 다섯 개(낮은 소리부터 0~9)다
export type Music = {
  endMs: number // 음악이 꺼지는 때. 줄이 먼저 끝날 수 있다
  stepMs: number
  bars: string
  corner: 'lt' | 'rt' | 'lb' | 'rb'
  beats?: number[]
}

export type Word = {
  text: string
  startMs: number
  endMs: number
  fontKey?: string
  effect?: Effect // 효과음에서 움직일 단어 하나에만 있다
  fly?: Fly // 소리 난 물건에서 튀어나올 글자
}

// 켜고 끄는 두 가지. 배경음악은 효과음 자막에 넣는다
export const isSound = (cue: Cue) => cue.cueType !== 'dialogue'

// 말하는 사람의 얼굴 가운데(x, y. 누군지 모르면 없다)와 줄이 떠 있는 동안 보인 얼굴들 [왼쪽, 위, 오른쪽, 아래]. 영상 화면 전체를 1로 본 자리다
export type Near = { x?: number; y?: number; faces: [number, number, number, number][] }

export type Cue = {
  id: number
  startMs: number
  endMs: number
  cueType: 'dialogue' | 'sfx' | 'bgm'
  text: string // 효과음과 음악은 대괄호까지 들어 있다
  speaker: string | null
  important?: boolean
  urgent?: boolean
  words?: Word[]
  // 움직임을 소리에 맞추는 칸. 때는 모두 영상 시작부터 ms다
  beats?: number[] // 박수, 노크, 문, 깨짐, 불처럼 순간에 나는 소리의 때
  swell?: [number, number, number][] // 웃음, 울음, 숨 하나하나의 [시작, 끝, 크기(0~1)]
  spans?: [number, number][] // 경적, 개, 고양이가 소리 낸 [시작, 끝]
  force?: number // 큰 소리는 크게, 작은 소리는 작게 움직인다. 1이 보통이다
  music?: Music
  turn?: boolean // 앞줄과 다른 사람이 말할 때 앞에 "- "를 붙인다
  near?: Near // 얼굴이 보이는 동안의 대사에만 있다
  song?: boolean // 노래 가사일 때 ♪로 감싼다
  original?: string // 옮기기 전의 원문
  language?: string // 원문 언어. 언어가 바뀌는 첫 줄에 [영어]처럼 붙인다
}

// 외국어를 옮긴 대사 가운데 언어가 바뀌는 첫 줄에만 언어 표시를 붙인다(dialogue.py).
export function languageTags(cues: Cue[]) {
  const tags = new Map<number, string>()
  let last: string | undefined
  for (const cue of cues) {
    if (cue.cueType !== 'dialogue') continue
    if (cue.language && cue.language !== last) tags.set(cue.id, cue.language)
    last = cue.language
  }
  return tags
}
