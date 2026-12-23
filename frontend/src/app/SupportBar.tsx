import { Link } from 'react-router'
import { useSupport } from '../a11y/support'
import Icon from '../shared/Icon'

// 시각 지원과 청각 지원을 어느 화면에서나 바로 켜고 끈다.
export default function SupportBar({ mobile = false }: { mobile?: boolean }) {
  const { support, setSupport } = useSupport()
  const both = support.visual && support.hearing

  // 켜짐/꺼짐 글자는 눈으로 보는 용도다. 스크린 리더는 aria-pressed로 상태를 읽는다.
  const state = (on: boolean) => <span className="support-state" aria-hidden="true">{on ? '켜짐' : '꺼짐'}</span>

  return (
    <div className="row support" role="group" aria-label="보기 지원">
      {!mobile && <span className="support-title" aria-hidden="true">보기 지원</span>}
      <button
        id="visual-support"
        type="button"
        className="button"
        aria-pressed={support.visual}
        onClick={() => setSupport({ ...support, visual: !support.visual })}
      >
        <Icon name="eye" /> 시각 지원 {state(support.visual)}
      </button>
      <button
        type="button"
        className="button"
        aria-pressed={support.hearing}
        onClick={() => setSupport({ ...support, hearing: !support.hearing })}
      >
        <Icon name="ear" /> 청각 지원 {state(support.hearing)}
      </button>
      {!mobile && (
        <>
          <button type="button" className="button" onClick={() => setSupport({ visual: !both, hearing: !both })}>
            {both ? '둘 다 끄기' : '둘 다 켜기'}
          </button>
          <Link to="/settings" className="support-more">자세한 설정</Link>
        </>
      )}
    </div>
  )
}
