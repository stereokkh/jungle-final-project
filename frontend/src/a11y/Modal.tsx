import { useEffect, useRef, type ReactNode } from 'react'
import { AnnounceRegion } from './announce'

// 열 때만 그린다. <dialog>와 showModal()이 초점 가두기, Esc로 닫기, 연 버튼으로 초점 돌려주기를 해 준다.
// 안에 있는 버튼은 close()를 불러서 닫는다. 바로 지우면 초점이 돌아가지 않는다.
export default function Modal({ title, onClose, children }: {
  title: string
  onClose: () => void
  children: (close: () => void) => ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (!ref.current!.open) ref.current!.showModal()
  }, [])

  function closed() {
    onClose()
    // 창을 연 버튼이 사라졌으면(지운 줄 등) 초점이 갈 곳이 없으므로 화면 제목으로 보낸다
    setTimeout(() => {
      if (document.activeElement === document.body) document.querySelector('h1')?.focus()
    })
  }

  return (
    <dialog ref={ref} className="modal" aria-label={title} onClose={closed}>
      <h2>{title}</h2>
      {children(() => ref.current!.close())}
      <AnnounceRegion />
    </dialog>
  )
}
