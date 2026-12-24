import { useEffect, useRef } from 'react'
import { clock } from '../../data/format'
import { SCRIPT, type ScriptLine } from '../../data/sample'

const textOf = (line: ScriptLine) =>
  line.kind === 'speech' ? `${line.speaker}: ${line.text}` : line.kind === 'description' ? `[해설] ${line.text}` : `[${line.text}]`

// 대본: 지금 줄을 강조하고, 줄을 누르면 그 장면으로 간다
export default function Transcript({ time, onSeek, onClose }: { time: number; onSeek: (to: number) => void; onClose: () => void }) {
  const listRef = useRef<HTMLUListElement>(null)
  const current = SCRIPT.findLast((line) => line.at <= time)?.at

  // 목록 안에서만 움직인다. scrollIntoView는 화면 전체를 움직인다
  useEffect(() => {
    const list = listRef.current!
    const line = list.querySelector<HTMLElement>('[aria-current]')
    if (line && !list.contains(document.activeElement)) list.scrollTop = line.offsetTop - 90
  }, [current])

  return (
    <section className="panel accent" aria-label="대본">
      <h2>대본 <button type="button" className="button" onClick={onClose}>대본 닫기</button></h2>
      <ul ref={listRef} role="list" className="transcript">
        {SCRIPT.map((line) => (
          <li key={line.at}>
            <button type="button" aria-current={line.at === current ? 'true' : undefined} onClick={() => onSeek(line.at)}>
              <b>{clock(line.at)}</b> {textOf(line)}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
