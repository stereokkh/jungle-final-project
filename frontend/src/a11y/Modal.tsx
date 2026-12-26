import { useEffect, useLayoutEffect, useRef, type MouseEvent, type ReactNode } from 'react'
import { AnnounceRegion } from './announce'
import { useSupport } from './support'

// 열 때만 그린다. <dialog>와 showModal()이 초점 가두기, Esc로 닫기, 연 버튼으로 초점 돌려주기를 해 준다.
// 안에 있는 버튼은 close()를 불러서 닫는다. 바로 지우면 초점이 돌아가지 않는다.
// anchor를 주면 그 버튼 옆에 붙은 작은 메뉴로 열린다(휴대폰은 화면 아래). 바깥을 누르면 닫힌다.
// 시각 지원 화면은 작은 메뉴 없이 늘 가운데에 큰 창으로 연다.
export default function Modal({ title, onClose, anchor: button, drawer = false, children }: {
  title: string
  onClose: () => void
  anchor?: HTMLElement | null
  drawer?: boolean // 왼쪽에서 나오는 메뉴
  children: (close: () => void) => ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const anchor = useSupport().support.visual ? null : button
  useEffect(() => {
    if (!ref.current!.open) ref.current!.showModal()
  }, [])

  useLayoutEffect(() => {
    if (!anchor) return
    const dialog = ref.current!
    if (!dialog.open) dialog.showModal()
    const from = anchor.getBoundingClientRect()
    const { offsetWidth: width, offsetHeight: height } = dialog
    const gap = 8
    // 버튼 아래 오른쪽 끝에 맞추고, 화면 밖으로 나가면 안쪽이나 위쪽으로 옮긴다
    const left = from.left + width + gap <= window.innerWidth ? from.left : Math.max(gap, from.right - width)
    const below = from.bottom + height + gap <= window.innerHeight
    dialog.style.setProperty('--left', `${left}px`)
    dialog.style.setProperty('--top', `${below ? from.bottom : Math.max(gap, from.top - height)}px`)
  }, [anchor])

  function closed() {
    onClose()
    // 창을 연 버튼이 사라졌으면(지운 줄 등) 초점이 갈 곳이 없으므로 화면 제목으로 보낸다
    setTimeout(() => {
      if (document.activeElement === document.body) document.querySelector('h1')?.focus()
    })
  }
  // 대화 상자의 바탕을 누르면 target이 대화 상자 자신이다
  function pressed(event: MouseEvent<HTMLDialogElement>) {
    if (!(anchor || drawer) || event.target !== ref.current) return
    const box = ref.current!.getBoundingClientRect()
    const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom
    if (!inside) ref.current!.close()
  }

  return (
    <dialog ref={ref} className={anchor ? 'modal popup' : drawer ? 'modal drawer' : 'modal'} aria-label={title} onClose={closed} onClick={pressed}>
      <h2>{title}</h2>
      {children(() => ref.current!.close())}
      <AnnounceRegion />
    </dialog>
  )
}
