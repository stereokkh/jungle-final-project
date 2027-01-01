import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router'
import { stopSpeaking } from './speech'

// 주소를 직접 열었을 때의 화면. 다른 화면으로 한 번 옮기면 null이 된다.
let openedKey: string | null | undefined

// [다시 시도]를 누르면 그 버튼이 사라진다. 다음에 그려지는 화면은 주소를 직접 연 것이라도 제목으로 초점을 옮기게 한다.
export const focusNextTitle = () => { openedKey = null }

// 화면이 바뀌면 브라우저 탭 제목을 바꾸고 초점을 새 화면의 제목으로 옮긴다.
// 이렇게 하지 않으면 스크린 리더 사용자는 화면이 바뀐 것을 알 수 없다. 돌려받은 ref를 <h1>에 붙인다.
// moveFocus가 거짓이면 초점은 옮기지 않는다. 곧 다른 제목으로 바뀌는 "불러오는 중" 화면이 쓴다. 초점을 두 번 옮기면 제목을 두 번 읽는다.
// focusTarget을 주면 제목 대신 그곳으로 옮긴다. 시청 화면은 유튜브처럼 플레이어로 옮겨 다음 Tab이 플레이어 버튼으로 가게 한다.
export function usePage(title: string, { moveFocus = true, focusTarget }: { moveFocus?: boolean; focusTarget?: () => HTMLElement | null } = {}) {
  const titleRef = useRef<HTMLHeadingElement>(null)
  const { key } = useLocation()

  useEffect(() => {
    document.title = `${title} - Audivia`
  }, [title])

  useEffect(() => {
    if (openedKey === undefined) openedKey = key
    if (key !== openedKey) {
      openedKey = null
      if (moveFocus) {
        window.scrollTo(0, 0)
        ;(focusTarget?.() ?? titleRef.current)?.focus()
      }
    } // 직접 열었을 때는 첫 Tab이 바로가기여야 하므로 초점을 옮기지 않는다
    return stopSpeaking // 다른 화면으로 가면 읽던 것을 멈춘다
  }, [key])

  return titleRef
}
