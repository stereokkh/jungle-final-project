import type { ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import { useSupport, type HearingOption, type Size, type VisualOption } from '../a11y/support'
import Switch from '../a11y/Switch'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import { useViewer } from '../data/ViewerProvider'

const SIZES: { value: Size; label: string }[] = [
  { value: 1, label: '보통' },
  { value: 2, label: '크게' },
  { value: 3, label: '아주 크게' },
]

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <div className="setting"><span>{label}{hint && <small>{hint}</small>}</span>{children}</div>
}

export default function SettingsPage() {
  const titleRef = usePage('설정')
  const navigate = useNavigate()
  const { openDialog, soon } = useApp()
  const { signedIn } = useViewer()
  const { support, setVisual, setHearing, toggleVisualOption, toggleHearingOption, toggleLetters, setSize } = useSupport()

  const visualSwitch = (name: VisualOption, label: string) => (
    <Switch label={label} checked={support.visual && support[name]} onChange={() => toggleVisualOption(name)} />
  )
  const hearingSwitch = (name: HearingOption, label: string) => (
    <Switch label={label} checked={support.hearing && support[name]} onChange={() => toggleHearingOption(name)} />
  )
  const sizes = (name: 'textSize' | 'captionSize', label: string) => (
    <div className="segments" role="group" aria-label={label}>
      {SIZES.map((size) => (
        <button key={size.value} type="button" aria-pressed={support[name] === size.value} onClick={() => setSize(name, size.value)}>{size.label}</button>
      ))}
    </div>
  )
  const openButton = (label: string, onClick: () => void) => (
    <button type="button" className="button" aria-label={`${label} 열기`} onClick={onClick}>열기</button>
  )

  const contrastOn = support.visual && support.highContrast
  useVoiceCommands([{
    phrase: contrastOn ? '고대비 꺼 줘' : '고대비 켜 줘',
    run: () => {
      toggleVisualOption('highContrast')
      announce(contrastOn ? '고대비를 껐습니다.' : '고대비를 켰습니다.')
    },
  }])

  const visual = (
    <section key="visual" className="settings">
      <div className="settings-head"><h2>시각 지원</h2><Switch label="시각 지원" checked={support.visual} onChange={() => setVisual(!support.visual)} /></div>
      <Row label="음성 해설" hint="대사 사이에 화면 내용을 읽어 줍니다.">{visualSwitch('description', '음성 해설')}</Row>
      <Row label="크게 보기" hint="글자와 버튼을 키웁니다.">{visualSwitch('large', '크게 보기')}</Row>
      {support.visual && support.large && (
        <div className="settings-sub">
          <Row label="글자·버튼 크기">{sizes('textSize', '글자·버튼 크기')}</Row>
          <Row label="자막 크기">{sizes('captionSize', '자막 크기')}</Row>
          <p className={`caption-preview size-${support.captionSize}`}>자막 미리 보기</p>
        </div>
      )}
      <Row label="고대비" hint="검은 바탕에 흰 글자와 노란 버튼으로 바꿉니다.">{visualSwitch('highContrast', '고대비')}</Row>
    </section>
  )
  const hearing = (
    <section key="hearing" className="settings">
      <div className="settings-head"><h2>청각 지원</h2><Switch label="청각 지원" checked={support.hearing} onChange={() => setHearing(!support.hearing)} /></div>
      <Row label="대사 자막" hint="말하는 사람과 대사를 보여 줍니다.">{hearingSwitch('speechCaptions', '대사 자막')}</Row>
      <Row label="한 글자씩 보기" hint="대사가 말에 맞춰 한 글자씩 나옵니다."><Switch label="한 글자씩 보기" checked={support.letterByLetter} onChange={toggleLetters} /></Row>
      <Row label="효과음 자막" hint="박수, 물 끓는 소리, 음악을 글자로 보여 줍니다.">{hearingSwitch('soundCaptions', '효과음 자막')}</Row>
      <Row label="자막 모양" hint="글꼴, 색, 위치를 고르는 화면으로 이어집니다.">{openButton('자막 모양', () => soon('자막 모양'))}</Row>
    </section>
  )

  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>설정</h1>
      <p className="sub">바꾸면 바로 적용되고 이 기기에 저장됩니다.</p>
      {/* 켠 지원을 위에 둔다. 청각 지원만 켰을 때 순서가 바뀐다 */}
      {support.hearing && !support.visual ? [hearing, visual] : [visual, hearing]}
      <section className="settings">
        <div className="settings-head"><h2>나머지 설정</h2></div>
        <Row label="계정">{openButton('계정', () => (signedIn ? openDialog('account') : navigate('/login', { state: { from: '/settings' } })))}</Row>
        <Row label="재생">{openButton('재생', () => soon('재생 설정'))}</Row>
        <Row label="알림">{openButton('알림', () => soon('알림 설정'))}</Row>
      </section>
    </>
  )
}
