import { announce } from '../a11y/announce'
import { useSupport } from '../a11y/support'
import Icon from '../shared/Icon'
import { useApp } from './AppContext'
import { useVisualToggle } from './useVisualToggle'

// 홈과 로그인 화면 맨 위에서 시각 지원과 소리까지 보여 주는 자막을 바로 켜고 끈다.
// 다른 화면이나 이 줄을 닫은 뒤에는 [접근성] 버튼이 같은 일을 한다.
export default function SupportBar({ mobile }: { mobile: boolean }) {
  const { support, setCaptions, change } = useSupport()
  const { toast } = useApp()
  const toggleVisual = useVisualToggle()
  const sounds = support.captions && support.captionKind === 'all'

  function toggleSounds() {
    setCaptions(sounds ? null : 'all')
    announce(sounds ? '자막을 껐습니다.' : '대사와 소리 자막을 켰습니다. 영상과 라이브에 처음부터 나옵니다.')
  }
  function close() {
    change({ barClosed: true })
    toast('보기 지원 줄을 닫았습니다. 설정에서 다시 켤 수 있어요.')
    requestAnimationFrame(() => document.querySelector('h1')?.focus()) // 누른 버튼이 사라지므로 화면 제목으로 보낸다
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
      <button type="button" className="toggle" aria-pressed={sounds} onClick={toggleSounds}>
        <Icon name="ear" />대사와 소리 자막 {state(sounds)}
      </button>
      <button type="button" className="icon-button support-close" aria-label="보기 지원 줄 닫기" onClick={close}><Icon name="close" /></button>
    </section>
  )
}
