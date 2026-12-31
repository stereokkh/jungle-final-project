import { useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { useSupport } from '../a11y/support'
import { ABOUT_PAGES } from '../data/about'
import { channelsOf } from '../data/channels'
import { TOPICS, topicPath } from '../data/topics'
import { channelPath } from '../data/types'
import { useViewer } from '../data/ViewerProvider'
import ChannelAvatar from '../features/videos/ChannelAvatar'
import Icon, { type IconName } from '../shared/Icon'
import { useApp } from './AppContext'

// also는 이 메뉴에 딸린 화면, more는 스크린 리더로만 덧붙여 읽는 설명이다
type Item = { to: string; label: string; icon: IconName; also?: string; more?: string }
const START: Item = { to: '/start', label: '시작 화면', icon: 'start', more: ', 큰 버튼 네 개' }
const HOME: Item = { to: '/', label: '홈', icon: 'home' }
const LIVE: Item = { to: '/live', label: '라이브', icon: 'live' }
const SUBSCRIPTIONS: Item = { to: '/subscriptions', label: '구독', icon: 'subscriptions' }
const LIBRARY: Item = { to: '/library', label: '내 페이지', icon: 'person' }
const LISTS: Item[] = [
  { to: '/library/history', label: '시청 기록', icon: 'history' },
  { to: '/library/playlist', label: '재생목록', icon: 'playlist' },
  { to: '/library/saved', label: '나중에 볼 영상', icon: 'saved' },
]
const SETTINGS: Item = { to: '/settings', label: '설정', icon: 'settings', also: '/settings' }
const MORE = ', 본 영상과 나중에 볼 영상'
// 시각 지원 화면의 줄인 메뉴와 아래쪽 메뉴. 큰 버튼 시작 화면으로 언제든 돌아가고, 자주 바꾸는 설정도 둔다.
const VISUAL: Item[] = [START, { ...HOME, also: '/search' }, { ...SUBSCRIPTIONS, also: '/channel' }, { ...LIBRARY, also: '/library', more: MORE }, SETTINGS]
const FEW = 7 // 처음에 보여 주는 구독 채널의 수

function Entry({ item, onMove }: { item: Item; onMove?: () => void }) {
  const { pathname } = useLocation()
  const current = pathname === item.to || (item.also !== undefined && pathname.startsWith(item.also))
  return (
    <li>
      <Link to={item.to} aria-current={current ? 'page' : undefined} onClick={onMove}>
        <Icon name={item.icon} /><span>{item.label}</span>{item.more && <span className="sr-only">{item.more}</span>}
      </Link>
    </li>
  )
}

// 이름을 누르면 그 화면으로 가고, 옆의 화살표로 아래 목록을 접는다. 가는 화면이 없는 묶음은 이름을 눌러 접는다.
// 시각 지원에서는 접어 두어, 메뉴를 지나가는 데 Tab을 스무 번 넘게 누르지 않게 한다.
function Part({ item, onMove, children }: { item: Omit<Item, 'to'> & { to?: string }; onMove?: () => void; children: ReactNode }) {
  const { pathname } = useLocation()
  const visual = useSupport().support.visual
  const [open, setOpen] = useState(!visual)
  const arrow = <Icon name="down" /> // 펼치면 위를 가리키게 돌린다(motion.css)
  const name = <><Icon name={item.icon} />{item.label}{visual && item.more && <span className="sr-only">{item.more}</span>}</>
  return (
    <section aria-label={item.label}>
      <h2>
        {item.to ? (
          <>
            <Link to={item.to} aria-current={pathname === item.to ? 'page' : undefined} onClick={onMove}>{name}</Link>
            <button type="button" className="icon-button" aria-expanded={open} aria-label={`${item.label} 목록`} onClick={() => setOpen(!open)}>{arrow}</button>
          </>
        ) : <button type="button" className="guide-more" aria-expanded={open} onClick={() => setOpen(!open)}>{name}{arrow}</button>}
      </h2>
      {/* 접은 목록은 초점도 받지 않고 읽히지도 않는다. 없애지 않고 두어야 부드럽게 접히고 펴진다 */}
      <div className="fold" data-open={open} inert={!open}><ul role="list">{children}</ul></div>
    </section>
  )
}

// 라이브와 주제별 영상. 유튜브처럼 홈이나 구독과 나란히 두지 않고 [더보기]에 모은다.
export function Explore({ onMove }: { onMove?: () => void }) {
  return (
    <>
      <Entry item={LIVE} onMove={onMove} />
      {TOPICS.map(({ name, icon }) => <Entry key={name} item={{ to: topicPath(name), label: name, icon }} onMove={onMove} />)}
    </>
  )
}

// 약관과 안내. 휴대폰에는 왼쪽 메뉴가 없어서 설정 맨 아래에 둔다.
export function FootLinks({ onMove }: { onMove?: () => void }) {
  const { pathname } = useLocation()
  return (
    <div className="guide-foot">
      {Object.entries(ABOUT_PAGES).map(([id, { name }]) => <Link key={id} to={`/about/${id}`} aria-current={pathname === `/about/${id}` ? 'page' : undefined} onClick={onMove}>{name}</Link>)}
    </div>
  )
}

// 왼쪽 메뉴. 본문 위로 열 때는 onMove로 닫는다. 약관과 안내는 유튜브처럼 맨 아래에 붙어 있고 나머지만 위아래로 움직인다.
export default function Guide({ onMove }: { onMove?: () => void }) {
  const { pathname } = useLocation()
  const { signedIn, subscribed } = useViewer()
  const { support } = useSupport()
  const [all, setAll] = useState(false)
  const channels = channelsOf(subscribed)
  return (
    <nav className="guide" aria-label="주 메뉴">
      <div className="guide-scroll">
        <ul role="list">{(support.visual ? [START, HOME] : [HOME]).map((item) => <Entry key={item.to} item={item} onMove={onMove} />)}</ul>
        {signedIn ? (
          <>
            <Part item={{ ...LIBRARY, more: MORE }} onMove={onMove}>{LISTS.map((item) => <Entry key={item.to} item={item} onMove={onMove} />)}</Part>
            <Part item={SUBSCRIPTIONS} onMove={onMove}>
              {channels.slice(0, all ? undefined : FEW).map(({ name, live }) => (
                <li key={name}>
                  <Link to={channelPath(name)} aria-current={pathname === channelPath(name) ? 'page' : undefined} onClick={onMove}>
                    <ChannelAvatar name={name} /><span>{name}</span>{live && <small><Icon name="live" /><span className="sr-only">라이브 중</span></small>}
                  </Link>
                </li>
              ))}
              {channels.length > FEW && (
                <li><button type="button" aria-expanded={all} onClick={() => setAll(!all)}><Icon name={all ? 'up' : 'down'} /><span>{all ? '간략히 보기' : '더 보기'}</span></button></li>
              )}
              <Entry item={{ to: '/subscriptions/channels', label: '모든 구독 채널', icon: 'playlist' }} onMove={onMove} />
            </Part>
          </>
        ) : (
          <>
            <ul role="list">{[LIBRARY, SUBSCRIPTIONS].map((item) => <Entry key={item.to} item={item} onMove={onMove} />)}</ul>
            {!pathname.startsWith('/login') && pathname !== '/signup' && (
              <div className="guide-login">
                <p>로그인하면 채널을 구독하고 영상에 좋아요와 댓글을 남길 수 있습니다.</p>
                <Link to="/login" state={{ from: pathname }} className="button outline" onClick={onMove}><Icon name="person" />로그인</Link>
              </div>
            )}
          </>
        )}
        <Part item={{ label: '더보기', icon: 'moreAcross', more: ', 라이브와 주제별 영상' }}><Explore onMove={onMove} /></Part>
        <ul role="list"><Entry item={SETTINGS} onMove={onMove} /></ul>
      </div>
      <FootLinks onMove={onMove} />
    </nav>
  )
}

// 줄인 메뉴: 그림 아래에 이름
export function GuideMini() {
  const { support } = useSupport()
  return (
    <nav className="guide-mini" aria-label="주 메뉴">
      <ul role="list">{(support.visual ? VISUAL : [HOME, SUBSCRIPTIONS, LIBRARY]).map((item) => <Entry key={item.to} item={item} />)}</ul>
    </nav>
  )
}

// 휴대폰의 아래쪽 메뉴
export function GuideTabs() {
  const { openDialog } = useApp()
  const { signedIn } = useViewer()
  const { support } = useSupport()
  if (support.visual) return <nav className="tabs" aria-label="주 메뉴"><ul role="list">{VISUAL.map((item) => <Entry key={item.to} item={item} />)}</ul></nav>
  return (
    <nav className="tabs" aria-label="주 메뉴">
      <ul role="list">
        <Entry item={HOME} />
        {signedIn && (
          <li><button type="button" aria-label="만들기" onClick={(event) => openDialog('create', event.currentTarget)}><Icon name="plus" /></button></li>
        )}
        <Entry item={SUBSCRIPTIONS} />
        <Entry item={LIBRARY} />
      </ul>
    </nav>
  )
}
