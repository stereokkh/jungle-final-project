import { useEffect, useMemo, useRef, type Ref } from 'react'
import Icon from '../../shared/Icon'
import { clock } from '../../data/format'
import { SCRIPT } from '../../data/sample'
import { languageTags, type Cue } from '../sound/types'
import type { Player } from './types'
import { usePlayerState } from './usePlayerState'

type Line = { key: string; startMs: number; text: string }
// 해설(#80)이 생기면 그것으로 바꾼다
const SCENES: Line[] = SCRIPT.filter((line) => line.cueType === 'description').map((line) => ({ key: `scene-${line.startMs}`, startMs: line.startMs, text: `[해설] ${line.text}` }))
function toLine(cue: Cue, language?: string): Line {
  const head = [cue.turn && '-', cue.speaker && `${cue.speaker}:`, language && `[${language}]`].filter(Boolean).join(' ')
  const body = cue.song ? `♪ ${cue.text} ♪` : cue.text
  return { key: `${cue.id}`, startMs: cue.startMs, text: head ? `${head} ${body}` : body }
}

// 대본: 지금 줄을 강조하고, 줄을 누르면 그 장면으로 간다
export default function Transcript({ cues, player, onSeek, onClose, ref }: {
  cues: Cue[]
  player: Player
  onSeek: (ms: number) => void
  onClose?: () => void
  ref?: Ref<HTMLElement>
}) {
  const listRef = useRef<HTMLUListElement>(null)
  const lines = useMemo(() => {
    const languages = languageTags(cues)
    return [...cues.map((cue) => toLine(cue, languages.get(cue.id))), ...SCENES].sort((a, b) => a.startMs - b.startMs)
  }, [cues])
  const current = usePlayerState(player, (state) => lines.findLast((line) => line.startMs <= state.currentMs)?.key ?? '')

  // 목록 안에서만 움직인다. scrollIntoView는 화면 전체를 움직인다
  useEffect(() => {
    const list = listRef.current!
    const line = list.querySelector<HTMLElement>('[aria-current]')
    if (line && !list.contains(document.activeElement)) list.scrollTop = line.offsetTop - 90
  }, [current])

  return (
    <section ref={ref} tabIndex={-1} className="panel script" aria-label="대본">
      {onClose && <h2>대본 <button type="button" className="icon-button" aria-label="대본 닫기" onClick={onClose}><Icon name="close" /></button></h2>}
      <ul ref={listRef} role="list" className="transcript">
        {lines.map((line) => (
          <li key={line.key}>
            <button type="button" aria-current={line.key === current ? 'true' : undefined} onClick={() => onSeek(line.startMs)}>
              <b>{clock(Math.floor(line.startMs / 1000))}</b> {line.text}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
