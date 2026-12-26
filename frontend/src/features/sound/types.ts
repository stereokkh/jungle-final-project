// 소리 자막 한 줄. 이름은 docs/interfaces/sound-caption.md(I3)를 따르고, 화면이 쓰는 것만 적었다.
export type Effect = 'slam' | 'hit' | 'ring' | 'shatter' | 'scream' | 'far' | 'fear' | 'sad'

export type Word = {
  text: string
  startMs: number
  endMs: number
  effect?: Effect // 효과음에서 움직일 단어 하나에만 있다
  fly?: { text: string; x: number; y: number } // 소리 난 물건에서 튀어나올 글자. x와 y는 영상 전체를 1로 본 자리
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
  words?: Word[]
}
