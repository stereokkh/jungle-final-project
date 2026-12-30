import { useLayoutEffect, useMemo, useRef } from 'react'
import { useSupport } from '../../a11y/support'
import { followPlayer, type Clock } from '../player/followPlayer'
import { effectOf, lineLookOf, lookClass, lookStyle, type CaptionLook, type LineLook } from './look'
import { marksOf, painterOf } from './lookMotion'
import { beatsOf, moveOf, SHARDS } from './motion'
import type { Cue } from './types'

// 자막 한 줄. 움직이거나 한 글자씩 나오는 줄도 스크린 리더에는 한 문장으로 읽힌다.
type Props = {
  cue: Cue
  player: Clock
  letterByLetter: boolean
  withSpeaker: boolean // 말하는 사람도 적을지
  language?: string
}
// look과 still은 자막 옵션의 본보기만 따로 준다. 시청 화면은 저장된 설정을 따른다
export default function CaptionLine({ look: given, still: stopped, ...props }: Props & { look?: CaptionLook; still?: boolean }) {
  const { lessMotion, support } = useSupport()
  const settings = given ?? support.captionLook
  const { cue } = props
  const look = useMemo(() => lineLookOf(settings, cue, support.highContrast), [settings, cue, support.highContrast])
  const still = (stopped ?? lessMotion) || look.amp === 0
  // 설정을 바꾸면 줄을 새로 그린다. 앞의 움직임이 글자에 남긴 모양이 섞이지 않게 하려는 것이다
  return <Line key={JSON.stringify([look, still])} {...props} look={look} still={still} />
}

function Line({ cue, player, letterByLetter, withSpeaker, language, look, still }: Props & { look: LineLook; still: boolean }) {
  const ref = useRef<HTMLSpanElement>(null)
  const move = useMemo(() => (still || cue.cueType !== 'sfx' ? null : moveOf(cue)), [cue, still])
  const effect = move?.effect
  const source = effectOf(cue) // 짧은 줄이면 effect와 다를 수 있다(moveOf)
  const beats = still || cue.cueType !== 'sfx' ? undefined : beatsOf(cue, effect)
  // 단어와 글이 서로 맞을 때만 한 글자씩 보여 준다
  const typing = letterByLetter && cue.cueType === 'dialogue' && cue.words?.map((word) => word.text).join(' ') === cue.text

  useLayoutEffect(() => {
    if (!effect && !typing && !beats) return
    const line = ref.current!
    const paint = effect || beats ? painterOf(line, cue, effect, source, look) : undefined
    return followPlayer(player, (now) => {
      paint?.(now)
      if (typing) for (const letter of line.querySelectorAll<HTMLElement>('[data-at]')) letter.style.visibility = now >= Number(letter.dataset.at) ? '' : 'hidden'
    })
  }, [player, cue, effect, source, typing, beats, look])

  const prefix = (
    <>
      {cue.turn && '- '}
      {withSpeaker && cue.speaker && <b>{cue.speaker}: </b>}
      {language && <b>[{language}] </b>}
    </>
  )
  const spoken = cue.song ? `♪ ${cue.text} ♪` : cue.text
  const className = `${cue.cueType === 'dialogue' ? 'speech' : cue.important ? 'sound important' : 'sound'} ${lookClass(look)}`
  const style = lookStyle(look)
  if (!move && !typing && !beats) return <span className={className} style={style}>{prefix}{spoken}</span>

  return (
    <span ref={ref} className={className} style={style}>
      {prefix}<span className="sr-only">{spoken}</span>
      <span aria-hidden="true" className="moving">
        <span className="whole">
          {cue.song && '♪ '}
          {move ? <Moving at={move.at} tokens={move.tokens} breaks={effect === 'burst'} /> : typing ? <Typed cue={cue} /> : cue.text}
          {cue.song && ' ♪'}
        </span>
        {source === 'shatter' && SHARDS.map(([clipPath]) => <span key={clipPath} className="shard" style={{ clipPath }}>{cue.text}</span>)}
      </span>
      {move && Array.from({ length: marksOf(look) }, (_, index) => <i key={index} aria-hidden="true" className="mark" />)}
    </span>
  )
}

// 대괄호는 움직이지 않게 단어에서 떼고, 혼자 다음 줄로 넘어가지 않게 단어 옆에 붙여 둔다
function Moving({ at, tokens, breaks }: { at: number; tokens: string[]; breaks: boolean }) {
  return tokens.map((token, index) => {
    if (index !== at) return <span key={index}>{index > 0 && ' '}<span className={index < at ? 'before' : 'after'}>{token}</span></span>
    const [, open, word, close] = /^(\[?)(.*?)(\]?)$/.exec(token)!
    return (
      <span key={index}>
        {index > 0 && ' '}
        <span className="keep">
          {open && <span className="before"><Letter text={open} breaks={breaks} /></span>}
          <span className="moving-word">{[...word].map((letter, order) => <span key={order} className="moving-letter"><Letter text={letter} breaks={breaks} /></span>)}</span>
          {close && <span className="after"><Letter text={close} breaks={breaks} /></span>}
        </span>
      </span>
    )
  })
}

// 터지는 글자에는 여섯 조각을 겹쳐 놓고, 터진 동안에만 조각을 보인다
function Letter({ text, breaks }: { text: string; breaks: boolean }) {
  if (!breaks) return text
  return (
    <span className="cell">
      <span className="solid">{text}</span>
      {SHARDS.map(([clipPath]) => <span key={clipPath} className="bit" style={{ clipPath }}>{text}</span>)}
    </span>
  )
}

// 아직 안 나온 글자도 자리를 차지해서 줄이 흔들리지 않는다. 단어의 시간을 글자 수로 똑같이 나눈다.
function Typed({ cue }: { cue: Cue }) {
  return cue.words!.map((word, index) => {
    const letters = [...word.text]
    return (
      <span key={index}>
        {index > 0 && ' '}
        {letters.map((letter, order) => <span key={order} data-at={word.startMs + ((word.endMs - word.startMs) * order) / letters.length}>{letter}</span>)}
      </span>
    )
  })
}
