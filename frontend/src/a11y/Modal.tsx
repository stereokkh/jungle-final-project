import { useEffect, useLayoutEffect, useRef, type KeyboardEvent, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import { AnnounceRegion } from './announce'
import { useSupport } from './support'
import { useIsMobile } from '../app/useIsMobile'
import { leaveBehind, still } from '../shared/motion'

// 열 때만 그린다. <dialog>와 showModal()이 초점 가두기, Esc로 닫기, 연 버튼으로 초점 돌려주기를 해 준다.
// 안에 있는 버튼은 close()를 불러서 닫는다. 바로 지우면 초점이 돌아가지 않는다.
// anchor를 주면 그 버튼 옆에 붙은 작은 메뉴로 열린다(휴대폰은 화면 아래).
// 유튜브처럼 창 바깥을 누르면 닫힌다. 가운데에 뜨는 큰 창도 같다. 닫히면 연 버튼으로 초점이 돌아간다.
// at을 주면 그 자리(우클릭한 곳)에 작은 메뉴로 열린다. 화면 밖으로 나가면 안쪽으로 옮긴다.
// 시각 지원 화면은 작은 메뉴 없이 늘 가운데에 큰 창으로 연다. attached면 시각 지원에서도 버튼 옆에 붙인다(계정 메뉴).
export default function Modal({ title, onClose, anchor: button, at: point, attached = false, drawer = false, describedBy, children }: {
  title: string
  describedBy?: string // 창이 열릴 때 제목과 함께 읽을 안내 글의 id
  onClose: () => void
  anchor?: HTMLElement | null
  at?: { x: number; y: number } | null
  attached?: boolean
  drawer?: boolean // 왼쪽에서 나오는 메뉴
  children: (close: () => void) => ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const visual = useSupport().support.visual
  const mobile = useIsMobile()
  const anchor = visual && !attached ? null : button
  const at = visual ? null : point
  useEffect(() => {
    if (!ref.current!.open) ref.current!.showModal()
  }, [])

  useLayoutEffect(() => {
    if (!anchor && !at) return
    const dialog = ref.current!
    if (!dialog.open) dialog.showModal()
    const from = anchor?.getBoundingClientRect() ?? new DOMRect(at!.x, at!.y, 0, 0)
    const gap = 8
    dialog.style.setProperty('--room', `${Math.floor(window.innerHeight - from.bottom) - gap * 2}px`) // 버튼 아래에 남은 높이. 긴 메뉴가 버튼을 덮지 않고 안에서 움직이게 할 때 쓴다
    const { offsetWidth: width, offsetHeight: height } = dialog
    // 버튼 아래 오른쪽 끝에 맞추고, 화면 밖으로 나가면 안쪽이나 위쪽으로 옮긴다
    const left = from.left + width + gap <= window.innerWidth ? from.left : Math.max(gap, from.right - width)
    const below = from.bottom + height + gap <= window.innerHeight
    dialog.style.setProperty('--left', `${left}px`)
    dialog.style.setProperty('--top', `${below ? from.bottom : Math.max(gap, from.top - height)}px`)
  }, [anchor, at, title]) // 제목이 바뀌면 내용의 높이도 바뀌므로(새 재생목록 등) 자리를 다시 잡는다

  // 닫히는 모습. PC의 작은 메뉴는 유튜브처럼 바로 사라지고, 나머지는 어두운 바탕이 함께 옅어진다(motion.css)
  function leave() {
    const dialog = ref.current!
    const popup = Boolean(anchor || at)
    if (still() || (popup && !mobile && !at)) return
    if (drawer || popup) leaveBehind(dialog, at && !mobile ? 100 : 200, document.body)
    if (at && !mobile) return
    const scrim = document.createElement('div')
    scrim.className = drawer ? 'scrim-leaving deep' : 'scrim-leaving'
    document.body.append(scrim)
    setTimeout(() => scrim.remove(), 200)
  }
  function closed() {
    leave()
    onClose()
    // 창을 연 버튼이 사라졌으면(지운 줄 등) 초점이 갈 곳이 없으므로 화면 제목으로 보낸다
    setTimeout(() => {
      if (document.activeElement === document.body) document.querySelector('h1')?.focus()
    })
  }
  // 대화 상자의 바탕을 누르면 target이 대화 상자 자신이다.
  // 창 안에서 누른 채 끌다가 바깥에서 뗀 것(글자 고르기 등)으로 닫히지 않게, 누르기 시작한 곳도 바깥이어야 닫는다.
  const outside = (event: MouseEvent<HTMLDialogElement> | PointerEvent<HTMLDialogElement>) => {
    if (event.target !== ref.current) return false
    const box = ref.current!.getBoundingClientRect()
    return !(event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom)
  }
  const downOutside = useRef(false)
  function pressed(event: MouseEvent<HTMLDialogElement>) {
    if (downOutside.current && outside(event)) ref.current!.close()
    downOutside.current = false
  }

  // 메뉴 안에서는 위아래 화살표와 Home, End로도 옮긴다(유튜브의 [더보기], 계정, 만들기 메뉴와 같다). Tab으로 옮기는 것도 그대로 된다.
  function move(event: KeyboardEvent<HTMLDialogElement>) {
    if (event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey) return
    const menu = (event.target as HTMLElement).closest('.menu')
    if (!menu) return
    const items = [...menu.querySelectorAll<HTMLElement>('a[href], button:not(:disabled)')]
    const now = items.indexOf(event.target as HTMLElement)
    const to = { ArrowDown: now + 1, ArrowUp: now - 1, Home: 0, End: items.length - 1 }[event.key]
    if (to === undefined || now < 0) return
    event.preventDefault()
    items[(to + items.length) % items.length].focus()
  }

  return (
    <dialog ref={ref} className={anchor || at ? 'modal popup' : drawer ? 'modal drawer' : 'modal'} aria-label={title} aria-describedby={describedBy} onClose={closed} onKeyDown={move} onPointerDown={(event) => { downOutside.current = outside(event) }} onClick={pressed}>
      <h2>{title}</h2>
      {children(() => ref.current?.close())}
      <AnnounceRegion />
    </dialog>
  )
}
