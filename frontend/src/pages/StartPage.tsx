import { Link } from 'react-router'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import Icon from '../shared/Icon'

// 시각 지원을 켜면 처음 나오는 화면. 누를 곳을 세 개로 줄였다.
export default function StartPage() {
  const titleRef = usePage('시각 지원 시작')
  const { openDialog } = useApp()
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="sr-only">시각 지원 시작 화면. 검색, 마이크, 홈이 있습니다.</h1>
      <div className="start">
        <Link to="/" state={{ focusSearch: true }} className="start-search"><Icon name="search" />검색</Link>
        <div className="start-mic"><button type="button" onClick={() => openDialog('mic')}><Icon name="mic" />마이크</button></div>
        <Link to="/"><Icon name="home" />홈</Link>
      </div>
    </>
  )
}
