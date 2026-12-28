// 소리 자막 한 줄. 이름은 docs/interfaces/sound-caption.md(I3)를 따르고, 화면이 쓰는 것만 적었다.
export type Effect =
  | 'slam' | 'hit' | 'ring' | 'shatter' | 'scream' | 'far' | 'fear' | 'sad'
  | 'laugh' | 'clap' | 'cheer' | 'whistle' | 'breath'

export type Fly = {
  text: string
  x: number // 영상 화면 전체를 1로 본 자리
  y: number
  to?: { x: number; y: number } // 떨어지는 글자가 닿을 자리
  path?: [number, number, number][] // [startMs 뒤 ms, x, y]
  startMs?: number
  lastMs?: number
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
  beats?: number[] // 박자를 맞춰 친 박수의 때(영상 시작부터 ms). 그때마다 글씨가 커졌다 돌아온다
  turn?: boolean // 앞줄과 다른 사람이 말할 때 앞에 "- "를 붙인다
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
