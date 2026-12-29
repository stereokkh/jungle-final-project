import { useLayoutEffect, useRef } from 'react'
import { useSupport } from '../../a11y/support'
import { followPlayer } from '../player/followPlayer'
import type { Player } from '../player/types'
import { beatScale, moveOf, paintWord, SHARDS } from './motion'
import type { Cue } from './types'

// 자막 한 줄. 움직이거나 한 글자씩 나오는 줄도 스크린 리더에는 한 문장으로 읽힌다.
export default function CaptionLine({
  cue,
  player,
  letterByLetter,
  withSpeaker,
  language,
}: {
  cue: Cue
  player: Player
  letterByLetter: boolean
  withSpeaker: boolean // 말하는 사람도 적을지
  language?: string
}) {
  const ref = useRef<HTMLSpanElement>(null)
  const { lessMotion: still } = useSupport()
  const beats = still || cue.cueType !== 'sfx' ? undefined : cue.beats // 박자가 있으면 단어 대신 줄 전체가 박자에 맞춰 커진다
  const move = still || beats || cue.cueType !== 'sfx' ? null : moveOf(cue)
  const effect = move?.effect
  // 단어와 글이 서로 맞을 때만 한 글자씩 보여 준다
  const typing = letterByLetter && cue.cueType === 'dialogue' && cue.words?.map((word) => word.text).join(' ') === cue.text

  useLayoutEffect(() => {
    if (!effect && !typing && !beats) return
    return followPlayer(player, (now) => {
      const line = ref.current!
      if (beats) line.querySelector<HTMLElement>('.whole')!.style.transform = `scale(${beatScale(beats, now)})`
      else if (effect) paintWord(line, cue, effect, now)
      else for (const letter of line.querySelectorAll<HTMLElement>('[data-at]')) letter.style.visibility = now >= Number(letter.dataset.at) ? '' : 'hidden'
    })
  }, [player, cue, effect, typing, beats])

  const prefix = (
    <>
      {cue.turn && '- '}
      {withSpeaker && cue.speaker && <b>{cue.speaker}: </b>}
      {language && <b>[{language}] </b>}
    </>
  )
  const spoken = cue.song ? `♪ ${cue.text} ♪` : cue.text
  const className = cue.cueType === 'dialogue' ? 'speech' : cue.important ? 'sound important' : 'sound'
  if (!move && !typing && !beats) return <span className={className}>{prefix}{spoken}</span>

  return (
    <span ref={ref} className={className}>
      {prefix}<span className="sr-only">{spoken}</span>
      <span aria-hidden="true" className="moving">
        <span className="whole">
          {cue.song && '♪ '}
          {move ? <Moving at={move.at} tokens={move.tokens} /> : typing ? <Typed cue={cue} /> : cue.text}
          {cue.song && ' ♪'}
        </span>
        {effect === 'shatter' && SHARDS.map(([clipPath]) => <span key={clipPath} className="shard" style={{ clipPath }}>{cue.text}</span>)}
      </span>
    </span>
  )
}

// 대괄호는 움직이지 않게 단어에서 떼고, 혼자 다음 줄로 넘어가지 않게 단어 옆에 붙여 둔다
function Moving({ at, tokens }: { at: number; tokens: string[] }) {
  return tokens.map((token, index) => {
    if (index !== at) return `${index ? ' ' : ''}${token}`
    const [, open, word, close] = /^(\[?)(.*?)(\]?)$/.exec(token)!
    return (
      <span key={index}>
        {index > 0 && ' '}
        <span className="keep">{open}<span className="moving-word">{[...word].map((letter, order) => <span key={order} className="moving-letter">{letter}</span>)}</span>{close}</span>
      </span>
    )
  })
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
