import { Component, useEffect, useRef, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { focusNextTitle } from '../a11y/usePage'

// 화면을 그리다 오류가 나도 앱 전체가 하얗게 멈추지 않게, 그 자리에 안내와 [다시 시도]를 보여 준다(docs/ux-messages.md 3.1).
// AppLayout이 본문을 감싸서, 화면 하나가 멈춰도 위쪽 줄과 메뉴는 그대로 쓸 수 있다. 틀까지 멈추면 main.tsx의 것이 받는다.
// 버튼을 누르거나 요청을 보내다 난 오류는 화면이 멈추지 않으므로 여기에 오지 않는다. 그것은 useAttempt가 알린다.
export default function CatchErrors({ children }: { children: ReactNode }) {
  return <Boundary place={useLocation().key}>{children}</Boundary>
}

// 그리는 중에 난 오류는 클래스로만 받을 수 있다(React). 오류의 내용은 React가 브라우저 콘솔에 남긴다.
class Boundary extends Component<{ place: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  // 메뉴로 다른 화면에 가면 안내를 지우고 그 화면을 그린다
  componentDidUpdate(before: { place: string }) {
    if (this.state.failed && before.place !== this.props.place) this.setState({ failed: false })
  }

  render() {
    return this.state.failed ? <Stopped onRetry={() => this.setState({ failed: false })} /> : this.props.children
  }
}

function Stopped({ onRetry }: { onRetry: () => void }) {
  const titleRef = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    document.title = '화면을 보여 주지 못했습니다 - Audivia'
    window.scrollTo(0, 0)
    titleRef.current?.focus() // 보던 것이 사라졌으므로 주소를 직접 연 화면에서도 제목으로 옮겨 읽게 한다
  }, [])
  return (
    <div className="page stopped">
      <h1 ref={titleRef} tabIndex={-1}>화면을 보여 주지 못했습니다</h1>
      <p>잠시 문제가 생겼습니다. 다시 시도해 주세요.</p>
      <div className="row">
        <button type="button" className="button primary" onClick={() => { focusNextTitle(); onRetry() }}>다시 시도</button>
        <Link to="/" className="button">홈으로 이동</Link>
      </div>
    </div>
  )
}
