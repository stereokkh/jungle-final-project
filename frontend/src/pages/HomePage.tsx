import { Link } from 'react-router'
import EmptyPage from './EmptyPage'

export default function HomePage() {
  return (
    <EmptyPage title="홈" text="추천 영상과 라이브가 들어갈 자리입니다.">
      {/* 영상 목록이 생기기 전까지 시청 화면으로 가는 임시 링크 */}
      <p><Link to="/watch/sample">시청 화면 보기</Link></p>
    </EmptyPage>
  )
}
