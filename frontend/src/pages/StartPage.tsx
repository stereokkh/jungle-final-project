import { useEffect } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { useSupport, usedStart } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { useIsMobile } from '../app/useIsMobile'
import { useNotices } from '../data/notices'
import Icon from '../shared/Icon'

// 시각 지원의 큰 버튼 화면. 누를 곳을 네 개로 줄였고, 새 알림이 있을 때만 하나가 더 있다.
export default function StartPage() {
  const { support } = useSupport()
  return support.visual ? <BigButtons /> : <Navigate to="/" replace /> // 시각 지원을 켜지 않고 주소로 들어오면 홈을 보여 준다
}

function BigButtons() {
  const { unread } = useNotices()
  const titleRef = usePage('시작 화면')
  const mobile = useIsMobile()
  const { change } = useSupport()
  const { openDialog, toast } = useApp()
  const navigate = useNavigate()
  useEffect(() => usedStart.set(true), []) // 이 화면을 쓴 뒤로는 로고가 이 화면으로 돌아온다(TopBar)
  return (
    <div className="start-page">
      <h1 ref={titleRef} tabIndex={-1} className="sr-only">시작 화면. 검색, 마이크, 홈, 설정이 있습니다.{unread > 0 && ` 새 알림 ${unread}개가 있습니다.`}</h1>
      <div className="start">
        <Link to="/" state={{ focusSearch: true }} className="start-search"><Icon name="search" />검색</Link>
        <button type="button" className="start-mic" onClick={() => openDialog('mic')}><Icon name="mic" />마이크</button>
        <Link to="/"><Icon name="home" />홈</Link>
        <Link to="/settings/visual" state={{ from: '/start' }}><Icon name="settings" />설정</Link>
      </div>
      {unread > 0 && <button type="button" className="wide-button" onClick={() => openDialog('notices')}><Icon name="bell" />새 알림 {unread}개</button>}
      {mobile && (
        <button type="button" className="wide-button plain" onClick={() => { change({ start: 'home' }); usedStart.set(false); navigate('/'); toast('다음부터 홈으로 시작합니다. 아래 메뉴의 [시작 화면]에서 다시 열 수 있습니다.') }}>다음부터 바로 홈으로 가기</button>
      )}
    </div>
  )
}
