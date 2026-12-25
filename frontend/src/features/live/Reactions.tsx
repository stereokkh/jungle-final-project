import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { useSupport } from '../../a11y/support'
import { useMember } from '../../app/useMember'
import { withObjectParticle } from '../../data/format'
import Icon from '../../shared/Icon'

const REACTIONS = [
  { icon: '❤️', name: '하트' }, { icon: '😄', name: '웃음' }, { icon: '🎉', name: '폭죽' }, { icon: '😳', name: '얼굴 붉힘' }, { icon: '💯', name: '100점' },
]
type Rising = { id: number; icon: string; x: number }

// 라이브에 보내는 리액션. 유튜브처럼 하트를 누르면 바로 보내고, 마우스를 올리거나 초점이 오면 위로 나머지가 펼쳐진다.
// 누가 보냈는지는 아무에게도 보이지 않는다. 리액션 API가 생기기 전까지 보낸 것은 이 화면에만 나온다.
// flowing이 참이면 다른 시청자가 보낸 예시가 떠오른다.
export default function Reactions({ flowing }: { flowing: boolean }) {
  const { support, lessMotion } = useSupport()
  const member = useMember()
  const [open, setOpen] = useState(false)
  const [rising, setRising] = useState<Rising[]>([])
  const count = useRef(0)

  function rise(icon: string) {
    const id = count.current++
    setRising((old) => [...old.slice(-20), { id, icon, x: Math.random() }])
    setTimeout(() => setRising((old) => old.filter((one) => one.id !== id)), 2000)
  }
  // 저절로 떠오르는 것은 움직임을 줄인 사람에게 보여 주지 않는다
  const others = flowing && !lessMotion && !support.visual
  useEffect(() => {
    if (!others) return
    const timer = setInterval(() => { if (Math.random() < 0.6) rise(REACTIONS[Math.floor(Math.random() ** 2 * REACTIONS.length)].icon) }, 1200)
    return () => clearInterval(timer)
  }, [others])

  // 손가락으로 연 것은 바깥을 누르면 닫는다
  const boxRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open || support.visual) return
    const outside = (event: PointerEvent) => { if (!boxRef.current?.contains(event.target as Node)) setOpen(false) }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open, support.visual])

  const send = ({ icon, name }: typeof REACTIONS[number]) => member('리액션을 보내려면', () => {
    rise(icon)
    announce(`${withObjectParticle(name)} 보냈습니다.`)
  })

  if (support.visual) {
    return (
      <>
        <button type="button" className="button" onClick={() => setOpen(true)}><Icon name="heart" />리액션</button>
        {open && (
          <Modal title="리액션 보내기" onClose={() => setOpen(false)}>
            {(close) => (
              <>
                <p className="sub">누가 보냈는지는 아무에게도 보이지 않습니다.</p>
                <div className="choices">
                  {REACTIONS.map((reaction) => (
                    <button key={reaction.name} type="button" onClick={() => { close(); setTimeout(() => send(reaction)) }}>
                      <span aria-hidden="true">{reaction.icon} </span>{reaction.name}
                    </button>
                  ))}
                </div>
                <button type="button" className="button" onClick={close}>닫기</button>
              </>
            )}
          </Modal>
        )}
      </>
    )
  }
  return (
    <div
      ref={boxRef}
      className="react"
      role="group"
      aria-label="리액션"
      onPointerEnter={() => setOpen(true)}
      onPointerLeave={(event) => { if (event.pointerType === 'mouse') setOpen(false) }}
      onFocus={() => setOpen(true)}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false) }}
      onKeyDown={(event) => { if (event.key === 'Escape' && open) { event.stopPropagation(); setOpen(false) } }}
    >
      <button type="button" className="icon-button filled" aria-label="하트 보내기" onClick={() => send(REACTIONS[0])}><Icon name="heart" /></button>
      {open && (
        <div className="react-more">
          {REACTIONS.map((reaction, index) => (
            // 하트는 바로 앞의 버튼과 같은 일을 하므로 키보드와 스크린 리더는 지나친다
            <button key={reaction.name} type="button" aria-label={`${reaction.name} 보내기`} aria-hidden={index === 0 || undefined} tabIndex={index === 0 ? -1 : undefined} onClick={() => send(reaction)}>{reaction.icon}</button>
          ))}
        </div>
      )}
      <div className="rising" aria-hidden="true">
        {rising.map(({ id, icon, x }) => <span key={id} style={{ '--x': x } as CSSProperties}>{icon}</span>)}
      </div>
    </div>
  )
}
