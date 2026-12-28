import { useEffect, useRef, type Ref } from 'react'
import Icon from '../../shared/Icon'
import { clock } from '../../data/format'
import { SCRIPT, type ScriptLine } from '../../data/sample'

const textOf = (line: ScriptLine) =>
  line.cueType === 'dialogue' ? `${line.speaker}: ${line.text}` : line.cueType === 'description' ? `[해설] ${line.text}` : `[${line.text}]`

// 대본: 지금 줄을 강조하고, 줄을 누르면 그 장면으로 간다
export default function Transcript({ time, onSeek, onClose, ref }: {
  time: number
  onSeek: (ms: number) => void
  onClose?: () => void
  ref?: Ref<HTMLElement>
}) {
  const listRef = useRef<HTMLUListElement>(null)
  const current = SCRIPT.findLast((line) => line.startMs <= time * 1000)?.startMs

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
        {SCRIPT.map((line) => (
          <li key={line.startMs}>
            <button type="button" aria-current={line.startMs === current ? 'true' : undefined} onClick={() => onSeek(line.startMs)}>
              <b>{clock(line.startMs / 1000)}</b> {textOf(line)}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
