import { useEffect, useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet, useLocation, useMatch, useNavigate, useOutletContext } from 'react-router'
import { AnnounceRegion } from '../a11y/announce'
import Modal from '../a11y/Modal'
import CatchErrors from '../app/CatchErrors'
import { useMedia } from '../app/useMedia'
import { session } from '../data/session'
import type { Video } from '../data/types'
import Avatar from '../shared/Avatar'
import Icon, { type IconName } from '../shared/Icon'
import AssistDialog from './AssistDialog'
import { keepFocus } from './keepFocus'

// 왼쪽 메뉴(Figma 「스트리머 페이지」의 「왼쪽 메뉴 순서」). 묶음 이름은 접고 펼치는 버튼이고, 그 아래가 화면이다
export const MENU: { name: string; icon: IconName; to?: string; items?: [string, string][] }[] = [
  { name: '대시보드', icon: 'dashboard', to: '/studio' },
  { name: '방송 관리', icon: 'live', items: [['방송하기', '/studio/live'], ['설정', '/studio/live/settings'], ['알림', '/studio/live/notices'], ['리허설 방송 하기', '/studio/live/rehearsal']] },
  { name: '분석', icon: 'chart', items: [['분석 개요', '/studio/stats'], ['라이브 분석', '/studio/stats/live'], ['동영상 분석', '/studio/stats/videos']] },
  { name: '시청자 관리', icon: 'person', items: [['팔로워', '/studio/viewers/followers'], ['구독자', '/studio/viewers/subscribers'], ['활동 제한', '/studio/viewers/restricted'], ['권한 관리', '/studio/viewers/managers']] },
  { name: '콘텐츠 관리', icon: 'playlist', items: [['라이브 스트리밍', '/studio/content/lives'], ['동영상', '/studio/content/videos'], ['내가 만든 클립', '/studio/content/my-clips'], ['내 채널의 클립', '/studio/content/channel-clips'], ['동영상 재생목록', '/studio/content/playlists']] },
  { name: '수익 관리', icon: 'money', items: [['수익 창출', '/studio/revenue']] },
]

const NARROW = '(width < 60rem)' // 이보다 좁으면 왼쪽 메뉴를 숨기고 메뉴 버튼으로 연다

// [만들기] 메뉴(Figma 「만들기 메뉴 — 스튜디오」). 자막과 해설은 자동으로 붙으므로(12/28 결정) 고른다고 적지 않는다
const CREATE: [string, IconName, string, string][] = [
  ['영상 올리기', 'upload', '/studio/upload', 'AI가 해설⁠·⁠자막을 자동으로 만듭니다'],
  ['방송하기', 'live', '/studio/live', '방송 제목을 정하고 OBS로 방송합니다'],
  ['새 클립 만들기', 'plus', '/studio/content/my-clips', '방송과 영상에서 짧은 장면을 잘라 만듭니다'],
]

// 영상 하나를 다루는 화면이 왼쪽 메뉴에 보여 줄 영상. 제목은 영상을 받기 전에도 알 수 있다
type Shown = { title?: string; video: Video | null }
export function useVideoMenu(title: string | undefined, video: Video | null) {
  const show = useOutletContext<(shown: Shown | null) => void>()
  useEffect(() => { show({ title, video }); return () => show(null) }, [show, title, video])
}

// 방송하는 사람이 쓰는 스튜디오의 틀(Figma S1~S21 공통): 위쪽 줄 + 왼쪽 메뉴 + 본문.
// 영상 하나를 편집할 때는 왼쪽이 그 영상의 메뉴로 바뀌고, 맨 위에 내 채널이 보인다.
// 다른 화면의 메뉴에는 채널을 다음 PR에서 넣기로 해서(12/28 결정) 아직 두지 않는다.
export default function StudioLayout() {
  const narrow = useMedia(NARROW)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false) // 좁은 화면에서 메뉴를 열었는지
  const [closed, setClosed] = useState<string[]>([]) // 접은 묶음
  const [dialog, setDialog] = useState<null | { kind: 'assist' | 'create' | 'account'; anchor?: HTMLElement }>(null)
  const [query, setQuery] = useState('')
  const editing = useMatch('/studio/videos/:videoId/edit')
  const [shown, setShown] = useState<Shown | null>(null)
  const me = session.use()
  const channel = shown?.video?.channel ?? { name: me?.name ?? '내 채널', picture_url: null }

  function search(event: FormEvent) {
    event.preventDefault()
    navigate(`/studio/content/videos?q=${encodeURIComponent(query.trim())}`)
  }
  const fold = (name: string) => setClosed(closed.includes(name) ? closed.filter((item) => item !== name) : [...closed, name])
  const link = (name: string, to: string, icon?: IconName) => (
    <NavLink to={to} end onClick={() => setOpen(false)}>
      {({ isActive }) => <>{icon && <Icon name={icon} />}<span>{name}</span>{isActive && <span className="st-now" aria-hidden="true">지금</span>}</>}
    </NavLink>
  )

  return (
    <div className="st-layout">
      <div className="skip">
        <button type="button" onClick={() => document.getElementById('main')?.focus()}>본문 바로가기</button>
      </div>
      <header className="st-top">
        {narrow && <button type="button" className="icon-button" aria-label="메뉴" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name="menu" /></button>}
        <Link to="/studio" className="st-logo" aria-label="Audivia 스튜디오 대시보드">Audivia 스튜디오</Link>
        <form className="st-search" role="search" onSubmit={search}>
          <input type="search" aria-label="내 채널에서 검색" placeholder="내 채널에서 검색" value={query} onChange={(event) => setQuery(event.target.value)} />
        </form>
        <div className="st-top-actions">
          <button type="button" className="button st-outline-accent" onClick={() => setDialog({ kind: 'assist' })}>접근성</button>
          <button type="button" className="button primary" onClick={(event) => setDialog({ kind: 'create', anchor: event.currentTarget })}>+ 만들기</button>
          <button type="button" className="button" onClick={(event) => setDialog({ kind: 'account', anchor: event.currentTarget })}>내 계정</button>
        </div>
      </header>
      <div className="st-body">
        {(!narrow || open) && (
          <nav className={narrow ? 'st-side open' : 'st-side'} aria-label={editing ? '동영상 메뉴' : '스튜디오 메뉴'}>
            {editing ? (
              <>
                <div className="st-side-channel"><Avatar name={channel.name} picture={channel.picture_url} /><p><small>내 채널</small><b>{channel.name}</b></p></div>
                <ul role="list">
                  <li>{link('동영상 목록으로', '/studio/content/videos', 'arrow')}</li>
                </ul>
                <div className="st-side-video">
                  <span className="st-thumb" aria-hidden="true">{shown?.video?.thumbnail_url && <img src={shown.video.thumbnail_url} alt="" onError={(event) => { event.currentTarget.hidden = true }} />}</span>
                  <p><small>편집하는 동영상</small><b>{shown?.title ?? '제목 없음'}</b></p>
                </div>
                <ul role="list">
                  <li className="st-single">{link('편집기', pathname, 'edit')}</li>
                  {shown?.video && <li className="st-single"><Link to={`/watch/${encodeURIComponent(shown.video.video_id)}`}><Icon name="play" /><span>다시보기 열기</span></Link></li>}
                </ul>
              </>
            ) : <ul role="list">
              {MENU.map((group) => group.to ? (
                <li key={group.name} className="st-single">{link(group.name, group.to, group.icon)}</li>
              ) : (
                <li key={group.name} className="st-group">
                  <button type="button" className="st-group-head" aria-expanded={!closed.includes(group.name)} onClick={() => fold(group.name)}>
                    <Icon name={group.icon} /><b>{group.name}</b>
                    <span className="st-fold" aria-hidden="true">{closed.includes(group.name) ? '펼치기' : '접기'}<Icon name={closed.includes(group.name) ? 'down' : 'up'} /></span>
                  </button>
                  {!closed.includes(group.name) && (
                    <ul role="list">
                      {group.items!.map(([name, to]) => <li key={to}>{link(name, to)}</li>)}
                    </ul>
                  )}
                </li>
              ))}
            </ul>}
          </nav>
        )}
        <main id="main" tabIndex={-1} className="st-main" key={pathname} onClickCapture={keepFocus}>
          <CatchErrors><Outlet context={setShown} /></CatchErrors>
        </main>
      </div>
      {dialog?.kind === 'assist' && <AssistDialog onClose={() => setDialog(null)} />}
      {dialog?.kind === 'create' && (
        <Modal title="만들기" anchor={dialog.anchor} onClose={() => setDialog(null)}>
          {(close) => (
            <>
              <div className="menu">
                {CREATE.map(([name, icon, to, about]) => (
                  <button key={name} type="button" onClick={() => { close(); navigate(to) }}>
                    <Icon name={icon} /><span className="create-item"><span>{name}</span><span className="create-about">{about}</span></span>
                  </button>
                ))}
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
      {dialog?.kind === 'account' && (
        <Modal title="내 계정" anchor={dialog.anchor} onClose={() => setDialog(null)}>
          {(close) => (
            <>
              <div className="menu">
                <button type="button" onClick={() => { close(); navigate('/') }}><Icon name="home" />시청 화면으로</button>
                <button type="button" onClick={() => { close(); navigate('/studio/live/settings') }}><Icon name="settings" />방송 설정</button>
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
      <AnnounceRegion page />
    </div>
  )
}
