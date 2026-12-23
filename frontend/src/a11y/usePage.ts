import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router'

// 화면이 바뀌면 브라우저 탭 제목을 바꾸고 초점을 새 화면의 제목으로 옮긴다.
// 이렇게 하지 않으면 스크린 리더 사용자는 화면이 바뀐 것을 알 수 없다. 돌려받은 ref를 <h1>에 붙인다.
export function usePage(title: string) {
  const titleRef = useRef<HTMLHeadingElement>(null)
  const { key } = useLocation()

  useEffect(() => {
    document.title = `${title} - Audivia`
  }, [title])

  useEffect(() => {
    if (key === 'default') return // 주소를 직접 열었을 때는 첫 Tab이 바로가기여야 하므로 옮기지 않는다
    window.scrollTo(0, 0)
    titleRef.current?.focus()
  }, [key])

  return titleRef
}
