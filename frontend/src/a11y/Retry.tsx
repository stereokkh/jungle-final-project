import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { AFTER_FOCUS, announce } from './announce'

const AT_LEAST = 500 // 바로 또 실패해도 다시 해 본 것을 알 수 있게, 불러오는 중이라는 글을 이만큼(ms)은 보여 준다

// 버튼 바로 앞의 제목. 여기로 초점을 옮기면 다음 Tab이 방금 받은 것으로 간다
export function titleBefore(button: HTMLElement) {
  const titles = [...(button.closest('main') ?? document).querySelectorAll<HTMLElement>('h1, h2, h3')]
  const title = titles.findLast((item) => item.getClientRects().length > 0 && item.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING)
  if (title && !title.hasAttribute('tabindex')) title.tabIndex = -1
  return title
}

// 플레이어의 [다시 시도]는 제목이 플레이어 아래에 있기도 해서, 플레이어로 옮긴다. 다음 Tab이 재생 위치와 재생 버튼으로 간다
export const playerOf = (button: HTMLElement) => button.closest<HTMLElement>('section.player')

// 받지 못했을 때의 안내와 [다시 시도]. 실패하지 않았으면 children을 보여 준다.
// 누른 버튼을 바로 지우면 초점이 화면 맨 앞으로 가서, 키보드와 화면 낭독기를 쓰는 사람은 보던 자리를 잃는다.
// 그래서 결과가 올 때까지 버튼을 그대로 둔다. 또 실패하면 초점은 버튼에 남고, 받으면 바로 앞의 제목으로 옮긴다.
// 안내 글이 role="alert"라 "불러오고 있습니다"와 또 실패한 까닭은 글이 바뀔 때 읽힌다. 받은 것은 done으로 알린다.
export default function Retry({ status, text, loading, done, more, onRetry, goTo = titleBefore, className, look = 'button', children }: {
  status: string // 'loading', 'failed', 그 밖(받음)
  text: string // 받지 못했을 때
  loading: string // 다시 받는 동안
  done?: string // 받았을 때 알릴 말. 화면이 따로 알리면 적지 않는다
  more?: string // 더 받을 것이 있을 때 같은 자리에 두는 버튼의 이름
  onRetry: (button: HTMLElement) => void
  goTo?: (button: HTMLElement) => HTMLElement | null | undefined // 받은 뒤 초점이 갈 곳
  className?: string
  look?: string
  children?: ReactNode
}) {
  const ref = useRef<HTMLButtonElement>(null)
  const [pressed, setPressed] = useState<{ at: number; name: string } | null>(null) // 눌러서 기다리는 중
  const name = pressed?.name ?? (status === 'failed' ? '다시 시도' : more)

  useLayoutEffect(() => {
    if (!pressed || status === 'loading') return
    if (status === 'failed') {
      const timer = setTimeout(() => setPressed(null), Math.max(0, pressed.at + AT_LEAST - Date.now()))
      return () => clearTimeout(timer)
    }
    // 기다리는 사이에 다른 곳으로 옮겨 갔으면 초점을 빼앗지 않는다
    if (document.activeElement === ref.current) goTo(ref.current!)?.focus()
    setPressed(null)
    if (done) setTimeout(() => announce(done, { readOnly: true }), AFTER_FOCUS)
  }, [status, pressed])

  if (!name) return children
  function press() {
    if (pressed) return
    setPressed({ at: Date.now(), name: name! })
    onRetry(ref.current!)
  }
  return (
    <div className={className}>
      {(pressed || status === 'failed') && <p role="alert">{pressed ? loading : text}</p>}
      <button ref={ref} type="button" className={look} aria-disabled={pressed ? true : undefined} onClick={press}>{name}</button>
    </div>
  )
}
