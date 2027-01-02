import type { CSSProperties, ReactNode } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { showsSounds, showsSpeech, TEXT_SIZES, THEMES, useSupport, type Start, type SupportOption } from '../a11y/support'
import Segments from '../a11y/Segments'
import Switch from '../a11y/Switch'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import { FootLinks } from '../app/Guide'
import { useIsMobile } from '../app/useIsMobile'
import { useViewer } from '../data/ViewerProvider'
import HiddenList from '../features/library/HiddenList'
import { CAPTION_COLORS, captionFontOf } from '../features/player/captionStyle'
import CaptionSize from '../features/player/CaptionSize'
import { CAPTION_BACK_CHOICES, CAPTION_CHOICES, CAPTION_COLOR_CHOICES, CAPTION_FONT_CHOICES, CAPTION_PLACE_CHOICES } from '../features/player/PlayerSettings'
import type { Clock } from '../features/player/followPlayer'
import CaptionLine from '../features/sound/CaptionLine'
import { styleNameOf } from '../features/sound/look'
import type { Cue } from '../features/sound/types'
import NotFoundPage from './NotFoundPage'
import SettingsFrame, { GROUPS, useSplitSettings, type Group } from './SettingsFrame'

// 화면 글자 크기. 자막 글자 크기(막대)와는 따로 고른다. 이름을 바꿀지는 멘토링 뒤에 정한다
const MOTIONS = [{ value: 'auto', label: '기기 설정대로' }, { value: 'less', label: '항상 줄이기' }]
const STARTS: { value: Start; label: string }[] = [{ value: 'home', label: '홈' }, { value: 'buttons', label: '큰 버튼' }]

// 어려운 말에는 한 줄 설명을 글자로 붙인다
function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <div className="setting"><span>{label}{hint && <small>{hint}</small>}</span>{children}</div>
}

// 자막 미리 보기에 넣는 줄. 움직이지 않는 소리라 시각은 쓰지 않는다
const PAUSED: Clock = { getCurrentMs: () => 0, getState: () => ({ paused: true }), on: () => () => {} }
const SPEECH_LINE: Cue = { id: 1, startMs: 0, endMs: 1, cueType: 'dialogue', text: '불을 중불로 줄여 주세요.', speaker: '진행자' }
const SOUND_LINE: Cue = { id: 2, startMs: 0, endMs: 1, cueType: 'sfx', text: '[기름 튀는 소리]', speaker: null }

const HINT = '바꾸면 바로 적용되고 이 기기에 저장됩니다.'

// 웹은 묶음마다 화면이 다르고, 휴대폰은 한 화면에 모두 있다
export default function SettingsPage() {
  const { group = 'view' } = useParams()
  const sections = useSections()
  if (!useSplitSettings()) return <AllSettings sections={sections} />
  if (!(group in sections)) return <NotFoundPage />
  return <SettingsFrame key={group} group={group as Group} hint={HINT}>{sections[group as keyof typeof sections]}</SettingsFrame>
}

function AllSettings({ sections: { view, visual, captions, others, recommend } }: { sections: Record<Exclude<Group, 'notifications' | 'shortcuts'>, ReactNode> }) {
  const titleRef = usePage('설정')
  // 큰 버튼 시작 화면에서 열면 시각 지원이 맨 앞에 온다
  const fromStart = useLocation().state?.from === '/start'
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>설정</h1>
      <p className="sub">{HINT}</p>
      {fromStart ? <>{visual}{view}</> : <>{view}{visual}</>}
      {captions}
      {others}
      {recommend}
      <FootLinks />
    </>
  )
}

// 묶음의 내용. 어느 화면에서나 같다.
function useSections() {
  const navigate = useNavigate()
  const { openDialog } = useApp()
  const { signedIn } = useViewer()
  const { support, setVisual, setCaptions, setTextSize, change, toggle } = useSupport()

  const option = (name: SupportOption, label: string) => <Switch label={label} checked={support[name]} onChange={() => toggle(name)} />
  const openButton = (label: string, onClick: () => void) => (
    <button type="button" className="button" aria-label={`${label} 열기`} onClick={onClick}>열기</button>
  )

  useVoiceCommands([{
    phrase: support.highContrast ? '고대비 꺼 줘' : '고대비 켜 줘',
    run: () => {
      toggle('highContrast')
      announce(support.highContrast ? '고대비를 껐습니다.' : '고대비를 켰습니다.')
    },
  }])

  const preview = {
    '--caption-size': `${support.captionSize}px`,
    '--caption-color': CAPTION_COLORS[support.captionColor],
    '--caption-font': captionFontOf(support.captionFont),
    '--caption-back': `rgb(8 8 8 / ${support.captionBack}%)`,
  } as CSSProperties

  const mobile = useIsMobile()
  const view = (
    <section className="settings">
      <div className="settings-head"><h2>{GROUPS.view.name}</h2></div>
      <Row label="글자 크기" hint="글자와 버튼을 함께 키웁니다."><Segments label="글자 크기" choices={TEXT_SIZES} value={support.textSize} onChange={setTextSize} /></Row>
      <Row label="고대비" hint="검은 바탕에 흰 글자와 노란 버튼으로 바꿉니다.">{option('highContrast', '고대비')}</Row>
      <Row label="화면 색" hint={support.highContrast ? '고대비를 켠 동안에는 고대비 색이 나옵니다.' : undefined}><Segments label="화면 색" choices={THEMES} value={support.theme} onChange={(theme) => change({ theme })} /></Row>
      <Row label="움직임 줄이기" hint="화면이 미끄러지거나 깜빡이는 움직임을 없앱니다."><Segments label="움직임 줄이기" choices={MOTIONS} value={support.lessMotion ? 'less' : 'auto'} onChange={(motion) => change({ lessMotion: motion === 'less' })} /></Row>
    </section>
  )
  const visual = (
    <section className="settings">
      <div className="settings-head"><h2>{GROUPS.visual.name}</h2></div>
      <Row label="시각 지원 화면" hint="글자와 버튼을 키우고, 영상에 번호와 듣기 버튼을 붙이고, 해설을 켭니다."><Switch label="시각 지원 화면" checked={support.visual} onChange={() => setVisual(!support.visual)} /></Row>
      <Row label="해설" hint="장면을 말로 설명합니다. 플레이어의 AD와 같습니다.">{option('description', '해설')}</Row>
      <Row label="시작 화면" hint="시각 지원을 켠 채로 사이트를 열면 처음 나오는 화면입니다. 큰 버튼은 검색, 마이크, 홈, 설정 네 개입니다.">
        <Segments label="시작 화면" choices={STARTS} value={support.start === 'ask' ? (mobile ? 'buttons' : 'home') : support.start} onChange={(start) => change({ start })} />
      </Row>
    </section>
  )

  const captions = (
    <section className="settings">
      <div className="settings-head"><h2>{GROUPS.captions.name}</h2></div>
      <Row label="자막" hint="소리는 박수, 물 끓는 소리, 음악을 글자로 보여 줍니다. 플레이어의 CC와 같습니다.">
        <Segments label="자막" choices={CAPTION_CHOICES} value={support.captions ? support.captionKind : 'off'} onChange={(kind) => setCaptions(kind === 'off' ? null : kind)} />
      </Row>
      <Row label="글자 크기"><CaptionSize /></Row>
      <Row label="글꼴"><Segments label="자막 글꼴" choices={CAPTION_FONT_CHOICES} value={support.captionFont} onChange={(captionFont) => change({ captionFont })} /></Row>
      <Row label="글자색"><Segments label="자막 글자색" choices={CAPTION_COLOR_CHOICES} value={support.captionColor} onChange={(captionColor) => change({ captionColor })} /></Row>
      <Row label="배경 진하기"><Segments label="자막 배경 진하기" choices={CAPTION_BACK_CHOICES} value={support.captionBack} onChange={(captionBack) => change({ captionBack })} /></Row>
      <Row label="대사 자리" hint="말하는 사람 옆을 고르면 대사가 얼굴을 피해 그 사람 가까이에 뜹니다. 누가 말하는지 모르면 가운데나 아래에 나옵니다."><Segments label="대사 자리" choices={CAPTION_PLACE_CHOICES} value={support.captionPlace} onChange={(captionPlace) => change({ captionPlace })} /></Row>
      <Row label="자막 옵션" hint={`프리셋을 고르고, 소리마다 움직임과 색을 바꾸거나 숨깁니다. 지금은 ${styleNameOf(support.captionLook)}입니다.`}>{openButton('자막 옵션', () => openDialog('look'))}</Row>
      <Row label="한 글자씩 보기" hint="대사가 말에 맞춰 한 글자씩 나옵니다.">{option('letterByLetter', '한 글자씩 보기')}</Row>
      <Row label="화면을 떠나면 멈추기" hint="다른 탭이나 창으로 가서 영상이 보이지 않으면 멈춥니다. 옆 모니터에 보이면 멈추지 않습니다. 라이브와 작은 창(PIP)은 그대로 재생합니다.">{option('pauseAway', '화면을 떠나면 멈추기')}</Row>
      <div className="caption-preview" role="img" aria-label="자막 미리 보기">
        <div className={support.captionBack === 0 ? 'captions bare' : 'captions'} style={preview}>
          {showsSounds(support.captionKind) && <CaptionLine cue={SOUND_LINE} player={PAUSED} letterByLetter={false} withSpeaker={false} />}
          {showsSpeech(support.captionKind) && <CaptionLine cue={SPEECH_LINE} player={PAUSED} letterByLetter={false} withSpeaker={support.captionKind === 'all'} />}
        </div>
      </div>
    </section>
  )
  const others = (
    <section className="settings">
      <div className="settings-head"><h2>{GROUPS.others.name}</h2></div>
      <Row label="계정">{openButton('계정', () => (signedIn ? openDialog('account') : navigate('/login', { state: { from: '/settings' } })))}</Row>
      {support.visual
        ? <Row label="다음 영상 자동재생" hint="영상이 끝나면 20초 뒤에 다음 영상을 재생합니다. 먼저 알려 드리고, Esc로 취소할 수 있습니다. 영상 아래의 버튼과 같습니다.">{option('visualAutoplay', '다음 영상 자동재생')}</Row>
        : <Row label="자동재생" hint="영상이 끝나면 다음 영상을 이어서 재생합니다.">{option('autoplay', '자동재생')}</Row>}
      <Row label="미리보기 재생" hint="영상 카드에 마우스를 올리면 소리 없이 재생합니다. 시각 지원 화면과 움직임 줄이기에서는 재생하지 않습니다.">{option('previews', '미리보기 재생')}</Row>
      <Row label="알림">{openButton('알림', () => navigate('/settings/notifications'))}</Row>
      <Row label="시청 기록">{openButton('시청 기록', () => navigate('/library/history'))}</Row>
      <Row label="키보드 단축키" hint="누를 키를 보고, 바꾸거나 끌 수 있습니다.">{openButton('키보드 단축키', () => navigate('/settings/shortcuts'))}</Row>
      <Row label="보기 지원 줄" hint="홈 맨 위의 시각 지원, 대사와 소리 자막 버튼입니다."><Switch label="보기 지원 줄" checked={!support.barClosed} onChange={() => toggle('barClosed')} /></Row>
    </section>
  )
  return { view, visual, captions, others, recommend: <HiddenList /> }
}
