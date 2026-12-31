import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import Segments from '../a11y/Segments'
import { useSupport } from '../a11y/support'
import Switch from '../a11y/Switch'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import LoginNeeded from '../app/LoginNeeded'
import { USE_SAMPLE } from '../data/api'
import type { NoticeOption } from '../data/mine'
import { useViewer } from '../data/ViewerProvider'
import Icon from '../shared/Icon'
import SettingsFrame, { SettingsNav, useSplitSettings } from './SettingsFrame'

// 유튜브의 [설정 > 알림]과 같은 순서. 우리 서비스에 없는 것(멘션, 콘텐츠 재사용, 프로모션)과 이메일은 뺐다.
const OPTIONS: { name: NoticeOption; label: string; hint: string }[] = [
  { name: 'subscriptions', label: '구독', hint: '구독한 채널의 활동을 알려 줍니다.' },
  { name: 'recommended', label: '맞춤 영상', hint: '본 영상을 바탕으로 좋아할 만한 영상을 알려 줍니다.' },
  { name: 'channel', label: '내 채널의 활동', hint: '내 채널이나 영상에 달린 댓글과 다른 활동을 알려 줍니다.' },
  { name: 'replies', label: '내 댓글의 활동', hint: '내 댓글에 달린 답글과 좋아요를 알려 줍니다.' },
  { name: 'making', label: '요청한 해설과 자막', hint: '만들기를 누른 영상의 해설이나 자막이 준비되면 알려 줍니다.' },
  { name: 'news', label: '새 소식', hint: '오디비아의 새 기능과 행사 소식을 알려 줍니다.' },
]

// 지금 서버와 이어져 실제로 오는 알림. 나머지는 알림을 보내 주는 서버 기능이 없어서, 눌러도 달라지지 않는 스위치 대신 [준비 중]이라고 적는다.
// 알림 API가 생기면 여기에 더한다. 서버 없이 화면만 보는 모드는 예시 알림이 있어 모두 고를 수 있다.
const works = (name: NoticeOption) => USE_SAMPLE || name === 'making'
const Soon = () => <b className="soon">준비 중</b>

const WHILE_WATCHING = [{ value: 'gather' as const, label: '모아서' }, { value: 'now' as const, label: '바로' }, { value: 'off' as const, label: '안 함' }]

export default function NotificationSettingsPage() {
  const { signedIn } = useViewer()
  const split = useSplitSettings()
  if (!signedIn) {
    return (
      <>
        {split && <SettingsNav group="notifications" />}
        <LoginNeeded name="알림 설정" icon="bell" title="받을 알림을 고르세요" text="로그인하면 어떤 알림을 받을지 고를 수 있습니다." />
      </>
    )
  }
  return <Options />
}

function Options() {
  const split = useSplitSettings()
  const { toast } = useApp()
  const { noticeOptions, toggleNoticeOption } = useViewer()
  const { support, change, toggle } = useSupport()
  const [desktop, setDesktop] = useState(() => 'Notification' in window && Notification.permission === 'granted')

  // 브라우저의 허락을 받아야 한다. 허락한 뒤 실제로 보내는 일은 서버가 필요하다.
  async function changeDesktop() {
    if (desktop) return setDesktop(false)
    const answer = 'Notification' in window ? await Notification.requestPermission().catch(() => 'denied') : 'denied'
    if (answer === 'granted') setDesktop(true)
    else toast('브라우저가 이 사이트의 알림을 막고 있습니다. 브라우저 설정에서 허용해 주세요.')
  }
  const hint = <>{!split && '언제, 어떤 알림을 받을지 고릅니다. '}{USE_SAMPLE ? <>채널마다 다르게 받으려면 <Link to="/subscriptions/channels" className="text-link">구독한 채널</Link>의 종을 누르세요.</> : '지금은 요청한 해설과 자막 알림을 받을 수 있습니다. 나머지 알림은 준비 중입니다.'}</>
  const sections = (
    <>
      {support.visual && (
        <section className="settings listed">
          <div className="settings-head"><h2>알리는 때</h2></div>
          <div className="setting">
            <span>영상을 보는 중에<small>모아서를 고르면 영상을 멈추거나 다 본 뒤에 몇 개가 왔는지만 알립니다.</small></span>
            <Segments label="영상을 보는 중에" choices={WHILE_WATCHING} value={support.whileWatching} onChange={(whileWatching) => change({ whileWatching })} />
          </div>
          <div className="setting"><span>하루에 한 번 모아 받기<small>라이브 알림은 바로 알리고, 나머지는 하루에 한 번 모아 알립니다.</small></span><Switch label="하루에 한 번 모아 받기" checked={support.daily} onChange={() => toggle('daily')} /></div>
        </section>
      )}
      <section className="settings listed">
        <div className="settings-head"><h2>데스크톱 알림</h2></div>
        <div className="setting"><span>이 브라우저에서 알림 받기<small>오디비아를 보고 있지 않아도 이 기기에서 알림을 받습니다.</small></span>{USE_SAMPLE ? <Switch label="이 브라우저에서 알림 받기" checked={desktop} onChange={() => void changeDesktop()} /> : <Soon />}</div>
      </section>
      <section className="settings listed">
        <div className="settings-head"><h2>내 환경설정</h2></div>
        {OPTIONS.map(({ name, label, hint }) => (
          <div key={name} className="setting"><span>{label}<small>{hint}</small></span>{works(name) ? <Switch label={label} checked={noticeOptions[name]} onChange={() => toggleNoticeOption(name)} /> : <Soon />}</div>
        ))}
      </section>
    </>
  )
  if (split) return <SettingsFrame group="notifications" hint={hint}>{sections}</SettingsFrame>
  return <Page hint={hint}>{sections}</Page>
}

function Page({ hint, children }: { hint: ReactNode; children: ReactNode }) {
  const titleRef = usePage('알림')
  return (
    <>
      <p className="crumb"><Link to="/settings"><Icon name="arrow" />설정</Link></p>
      <h1 ref={titleRef} tabIndex={-1}>알림</h1>
      <p className="sub">{hint}</p>
      {children}
    </>
  )
}
