import { useEffect, useRef, type KeyboardEvent } from 'react'
import Modal from '../../a11y/Modal'
import Icon, { type IconName } from '../../shared/Icon'

export type MenuItem = {
  name: string
  icon: IconName
  run: () => void
  checked?: boolean // 켜고 끄는 항목(연속 재생). 켜져 있으면 오른쪽에 체크 표시가 나온다
}

// 영상 위에서 우클릭하거나, 플레이어 안에서 Shift+F10·메뉴 키를 누르면 여는 메뉴(유튜브의 우클릭 메뉴).
// 다른 [더보기] 메뉴와 같은 작은 창(Modal)을 쓰고, 누른 자리에 연다. 시각 지원에서는 다른 메뉴처럼 가운데 큰 창으로 연다.
// 화면 낭독기가 메뉴로 읽도록 menu, menuitem 역할을 주고, 위아래 화살표·Home·End로 옮긴다. Esc로 닫으면 연 곳으로 초점이 돌아간다.
export default function PlayerMenu({ at, items, onClose }: { at: { x: number; y: number }; items: MenuItem[]; onClose: () => void }) {
  // 메뉴 위에서 다시 우클릭해도 브라우저 메뉴가 겹쳐 뜨지 않게 한다. 메뉴 바깥(창의 바탕)을 우클릭하면 왼쪽 클릭처럼 메뉴를 닫는다
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const dialog = ref.current!.closest('dialog')!
    const stop = (event: MouseEvent) => {
      event.preventDefault()
      const box = dialog.getBoundingClientRect()
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) dialog.close()
    }
    dialog.addEventListener('contextmenu', stop)
    return () => dialog.removeEventListener('contextmenu', stop)
  }, [])
  function move(event: KeyboardEvent<HTMLDivElement>) {
    const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('button')]
    const now = buttons.indexOf(document.activeElement as HTMLButtonElement)
    const to = { ArrowDown: now + 1, ArrowUp: now - 1, Home: 0, End: buttons.length - 1 }[event.key]
    if (to === undefined) return
    event.preventDefault()
    buttons[(to + buttons.length) % buttons.length].focus()
  }
  return (
    <Modal title="영상 메뉴" at={at} onClose={onClose}>
      {(close) => (
        <>
          <div ref={ref} className="menu player-menu" role="menu" aria-label="영상 메뉴" onKeyDown={move}>
            {items.map(({ name, icon, run, checked }) => (
              <button
                key={name}
                type="button"
                role={checked === undefined ? 'menuitem' : 'menuitemcheckbox'}
                aria-checked={checked}
                onClick={() => { close(); run() }}
              >
                <Icon name={icon} />{name}{checked !== undefined && <span className="menu-check"><Icon name="check" /></span>}
              </button>
            ))}
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}
