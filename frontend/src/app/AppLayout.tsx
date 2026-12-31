import { useCallback, useEffect, useMemo, useRef, useState, type FocusEvent } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'
import { AnnounceRegion } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { keyOf, shortcuts } from '../a11y/shortcuts'
import { startsWithButtons, useSupport } from '../a11y/support'
import { expired } from '../data/session'
import type { Video } from '../data/types'
import MiniPlayer from '../features/player/MiniPlayer'
import LookDialog from '../features/sound/LookDialog'
import MicDialog from '../features/voice/MicDialog'
import { AppContext, type DialogName, type MenuOptions, type ToastAction, type VoiceCommand } from './AppContext'
import CatchErrors from './CatchErrors'
import { AccountDialog, BarClosedDialog, CreateDialog, LoginDialog, QuickSettingsDialog, SaveDialog, ExploreDialog, ShareDialog, ShortcutsDialog, StartDialog, VideoMenu } from './dialogs'
import ReportDialog from '../features/videos/ReportDialog'
import Guide, { GuideMini, GuideTabs } from './Guide'
import Notices from './Notices'
import OfflineBar from './OfflineBar'
import Icon from '../shared/Icon'
import SupportBar from './SupportBar'
import TopBar from './TopBar'
import { leaveTrail, WATCHING } from './trail'
import { useIsMobile } from './useIsMobile'
import { useMedia } from './useMedia'
import { useArrivedNotices } from './useArrivedNotices'
import VisualNotices from './VisualNotices'

const WIDE = '(width >= 82rem)' // 이보다 넓으면 왼쪽 메뉴를 펼쳐 둔다

// 바로가기를 로고 바로 옆에 보여 준다. 위쪽 줄은 보기 지원 줄이 있으면 그 아래에 있고 화면을 내리면 맨 위에 붙으므로, 나타날 때마다 잰다.
function besideLogo({ target }: FocusEvent<HTMLElement>) {
  const logo = document.querySelector('.logo')?.getBoundingClientRect()
  Object.assign(target.style, logo ? { top: `${logo.top}px`, left: `${logo.right + 12}px` } : { top: '', left: '' })
}

// 모든 화면의 공통 틀. 유튜브와 같은 배치이고, 시각 지원 화면은 같은 색과 자리에서 크기와 순서만 다르다.
export default function AppLayout() {
  const mobile = useIsMobile()
  const wide = useMedia(WIDE)
  const { support, setVisual } = useSupport()
  const { pathname, key } = useLocation()
  const [firstKey] = useState(key)
  const [dialog, setDialog] = useState<{ name: DialogName; anchor?: HTMLElement } | null>(null)
  const [loginReason, setLoginReason] = useState('') // 비어 있지 않으면 로그인 안내 창이 열린다
  const [menu, setMenu] = useState<{ video: Video; anchor?: HTMLElement; options?: MenuOptions } | null>(null)
  const [shared, setShared] = useState<{ path: string; seconds?: number } | null>(null)
  const [saving, setSaving] = useState<{ video: Video; anchor?: HTMLElement } | null>(null)
  const [reporting, setReporting] = useState<Video | null>(null)
  const [message, setMessage] = useState<{ text: string; action?: ToastAction } | null>(null)
  const [toastHeld, setToastHeld] = useState(false) // 가리키거나 초점이 있는 동안에는 사라지지 않는다
  const [commands, setAllCommands] = useState<Record<string, VoiceCommand[]>>({})
  const setCommands = useCallback((owner: string, next: VoiceCommand[]) => setAllCommands((old) => ({ ...old, [owner]: next })), [])
  const closeDialog = () => setDialog(null)

  const embed = pathname.startsWith('/embed/') // 다른 사이트에 붙인 화면. 플레이어 말고는 아무것도 두지 않는다
  const playing = embed || WATCHING.test(pathname)
  // 넓으면 메뉴를 펼치거나 작게 줄이고, 좁거나 영상을 보는 화면에서는 본문 위로 연다
  const [pinned, setPinned] = useState(true)
  const [drawer, setDrawer] = useState(false)
  // 설정은 유튜브처럼 왼쪽 메뉴 자리에 설정 메뉴를 둔다(SettingsFrame). 휴대폰은 설정이 한 화면이다.
  const settings = pathname.startsWith('/settings') && !mobile
  const beside = wide && !playing && !settings

  const toast = useCallback((text: string, action?: ToastAction) => setMessage({ text, action }), [])
  const app = useMemo(
    () => ({
      dialog: dialog?.name ?? null,
      openDialog: (name: DialogName, anchor?: HTMLElement) => setDialog({ name, anchor }),
      askLogin: setLoginReason,
      openVideoMenu: (video: Video, anchor?: HTMLElement, options?: MenuOptions) => setMenu({ video, anchor, options }),
      share: (path: string, seconds?: number) => setShared({ path, seconds }),
      saveTo: (video: Video, anchor?: HTMLElement) => setSaving({ video, anchor }),
      report: setReporting,
      toast,
      soon: (name: string) => toast(`${name}: 아직 준비 중입니다.`),
      setCommands,
    }),
    [dialog, toast, setCommands],
  )
  useArrivedNotices(app)
  const navigate = useNavigate()
  const here = useRef(pathname)
  useEffect(() => {
    here.current = pathname
    leaveTrail(pathname)
  }, [pathname, key])
  useEffect(() => {
    if (!message || toastHeld) return
    const timer = setTimeout(() => setMessage(null), message.action ? 10_000 : 5000)
    return () => clearTimeout(timer)
  }, [message, toastHeld])

  // 쓰는 중에 로그인이 끝나면 까닭을 알리고, 다시 로그인하면 보던 화면으로 돌아온다
  const ended = expired.use()
  useEffect(() => {
    if (ended > 0) toast('로그인이 필요합니다. 로그인한 지 오래되어 로그아웃했습니다.', { label: '로그인', run: () => navigate('/login', { state: { from: here.current } }) })
  }, [ended, toast, navigate])

  // 마이크 단축키. 글자 하나로 된 키는 말로 입력하는 사람과 부딪치므로 두 키를 함께 누른다(KWCAG 6.1.4). 기본값은 Alt+M이고 설정에서 바꾸거나 끌 수 있다.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (shortcuts.userOf(keyOf(event)) !== 'mic' || document.querySelector('dialog[open]')) return
      event.preventDefault()
      setDialog({ name: 'mic' })
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [])

  // 마우스를 올리거나 초점이 가서 나온 버튼 이름은 Esc로 닫을 수 있다(WCAG 1.4.13). 다른 곳으로 옮기면 다시 나온다.
  useEffect(() => {
    const root = document.documentElement
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') root.dataset.tips = 'off' }
    const open = (event: Event) => {
      delete root.dataset.tips
      // 화면 맨 아래에서는 이름이 잘리므로 버튼 위에 띄운다
      const button = (event.target as Element | null)?.closest?.<HTMLElement>('[data-tip]')
      if (button) button.dataset.tipSide = button.getBoundingClientRect().bottom + 48 > window.innerHeight ? 'above' : 'below'
    }
    document.addEventListener('keydown', close)
    document.addEventListener('focusin', open)
    document.addEventListener('pointerover', open)
    return () => {
      document.removeEventListener('keydown', close)
      document.removeEventListener('focusin', open)
      document.removeEventListener('pointerover', open)
    }
  }, [])

  // 사이트를 열었을 때 고른 첫 화면을 보여 준다
  useEffect(() => {
    if (pathname === '/' && startsWithButtons(support, mobile)) navigate('/start', { replace: true })
    // 처음 열 때만 옮긴다. 그 뒤에 [홈]을 누르면 홈이 나온다.
  }, [])

  const focus = (id: string) => document.getElementById(id)?.focus()
  // 첫 바로가기. 화면 낭독기 사용자는 사이트의 접근성 창을 잘 열지 않으므로, 한 번 누르면 바로 시각 지원이 켜진다.
  // 켜고 나면 같은 자리가 [접근성 설정 바로가기]가 되어, 끄거나 다른 설정을 바꿀 때는 창을 연다. 홈에서 켜는 방법은 useVisualToggle과 같다.
  function turnOnVisual() {
    const asks = support.start === 'ask' && !mobile
    setVisual(true, { told: asks })
    if (asks) app.openDialog('start') // 어느 화면에서 켜든 처음 한 번 묻는다
    else if (pathname === '/' && startsWithButtons({ ...support, visual: true }, mobile)) navigate('/start')
  }
  const start = pathname === '/start' // 시각 지원 시작 화면은 큰 버튼만 보여 준다
  const visual = support.visual
  const supportBar = (pathname === '/' || pathname.startsWith('/login') || pathname === '/signup') && !support.barClosed

  return (
    <AppContext value={app}>
      <div className="layout">
        {!embed && <div className="skip" onFocus={besideLogo}>
          {visual
            ? <button type="button" onClick={() => app.openDialog('quick')}>접근성 설정 바로가기</button>
            : <button type="button" onClick={turnOnVisual}>시각 지원 켜기</button>}
          <button type="button" onClick={() => focus('main')}>본문 바로가기</button>
          {visual && !start && <button type="button" onClick={() => focus('mic-button')}>마이크 바로가기</button>}
        </div>}

        {supportBar && <SupportBar mobile={mobile} />}
        {/* 화면을 옮길 때 맨 위로 지나가는 가는 줄(유튜브의 빨간 줄). 눈으로만 보는 것이고, 화면이 바뀐 것은 새 제목의 초점이 알린다 */}
        {key !== firstKey && <div key={key} className="nav-progress" aria-hidden="true" />}
        {!start && !embed && (
          <TopBar
            key={pathname}
            mobile={mobile}
            supportBar={supportBar}
            menuOpen={beside ? pinned : drawer}
            onToggleMenu={() => (beside ? setPinned(!pinned) : setDrawer(true))}
          />
        )}

        <div className="body">
          {!mobile && !start && !playing && !settings && (
            <div className={beside && pinned ? 'guide-slot' : 'guide-slot mini'}>{beside && pinned ? <Guide /> : <GuideMini />}</div>
          )}
          <main id="main" tabIndex={-1} className={start ? 'main-start' : playing ? 'main-playing' : settings ? 'main-settings' : undefined}>
            <CatchErrors><Outlet /></CatchErrors>
          </main>
        </div>

        <div className="bottom">
          <div className="toast" role="status" onMouseEnter={() => setToastHeld(true)} onMouseLeave={() => setToastHeld(false)} onFocus={() => setToastHeld(true)} onBlur={() => setToastHeld(false)}>
            {message?.text}
            {message?.action && <button type="button" onClick={() => { message.action!.run(); setMessage(null); setToastHeld(false) }}>{message.action.label}</button>}
          </div>
          <OfflineBar />
          {mobile && !start && !embed && (visual || !playing) && <GuideTabs />}
        </div>
      </div>

      {drawer && (
        <Modal title="메뉴" drawer onClose={() => setDrawer(false)}>
          {(close) => (
            <>
              <div className="drawer-head">
                <button type="button" className="icon-button" aria-label="메뉴 닫기" onClick={close}><Icon name="menu" /></button>
                <Link to="/" className="logo" aria-label="Audivia 홈" onClick={close}>Audivia</Link>
              </div>
              <Guide onMove={close} />
            </>
          )}
        </Modal>
      )}
      {dialog?.name === 'mic' && <MicDialog commands={Object.values(commands).flat()} onClose={closeDialog} />}
      {dialog?.name === 'quick' && <QuickSettingsDialog onClose={closeDialog} />}
      {dialog?.name === 'barClosed' && <BarClosedDialog onClose={closeDialog} />}
      {dialog?.name === 'create' && <CreateDialog anchor={dialog.anchor} onClose={closeDialog} />}
      {dialog?.name === 'notices' && (visual || !dialog.anchor ? <VisualNotices onClose={closeDialog} /> : <Notices anchor={dialog.anchor} onClose={closeDialog} />)}
      {dialog?.name === 'start' && <StartDialog onClose={closeDialog} />}
      {dialog?.name === 'explore' && <ExploreDialog onClose={closeDialog} />}
      {dialog?.name === 'shortcuts' && <ShortcutsDialog onClose={closeDialog} />}
      {dialog?.name === 'look' && <LookDialog onClose={closeDialog} />}
      {dialog?.name === 'account' && <AccountDialog anchor={dialog.anchor} onClose={closeDialog} />}
      {loginReason && <LoginDialog reason={loginReason} onClose={() => setLoginReason('')} />}
      {menu && <VideoMenu video={menu.video} anchor={menu.anchor} options={menu.options} onClose={() => setMenu(null)} />}
      {shared && <ShareDialog {...shared} onClose={() => setShared(null)} />}
      {saving && <SaveDialog {...saving} onClose={() => setSaving(null)} />}
      {reporting && <ReportDialog video={reporting} onClose={() => setReporting(null)} />}
      {!playing && !visual && <MiniPlayer />}
      <AnnounceRegion page />
    </AppContext>
  )
}
