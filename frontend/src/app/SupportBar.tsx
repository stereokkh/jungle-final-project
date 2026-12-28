import { Link, useNavigate } from 'react-router'
import { useSupport } from '../a11y/support'
import Icon from '../shared/Icon'

// 홈 맨 위에서 시각 지원과 청각 지원을 바로 켜고 끈다. 다른 화면에서는 [접근성] 버튼이 같은 일을 한다.
export default function SupportBar({ mobile }: { mobile: boolean }) {
  const { support, setVisual, setHearing } = useSupport()
  const navigate = useNavigate()
  const both = support.visual && support.hearing

  function toggleVisual() {
    setVisual(!support.visual)
    if (!support.visual) navigate('/start')
  }

  function toggleBoth() {
    setVisual(!both)
    setHearing(!both)
  }

  // 켜짐/꺼짐 글자는 눈으로 보는 용도다. 스크린 리더는 aria-pressed로 상태를 읽는다.
  // 휴대폰에서는 자리가 좁아 켜짐만 적는다.
  const state = (on: boolean) => (on || !mobile) && <small aria-hidden="true">{on ? '켜짐' : '꺼짐'}</small>

  return (
    <section className="support-bar" aria-label="보기 지원">
      {!mobile && <b aria-hidden="true">보기 지원</b>}
      <button type="button" className="toggle" aria-pressed={support.visual} onClick={toggleVisual}>
        <Icon name="eye" />시각 지원 {state(support.visual)}
      </button>
      <button type="button" className="toggle" aria-pressed={support.hearing} onClick={() => setHearing(!support.hearing)}>
        <Icon name="ear" />청각 지원 {state(support.hearing)}
      </button>
      <button type="button" className="toggle" onClick={toggleBoth}>둘 다 {both ? '끄기' : '켜기'}</button>
      {!mobile && <Link to="/settings" className="support-more">자세한 설정</Link>}
    </section>
  )
}
