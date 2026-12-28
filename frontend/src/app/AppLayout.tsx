import { useCallback, useEffect, useMemo, useState } from 'react'
import { Outlet, useLocation } from 'react-router'
import { AnnounceRegion } from '../a11y/announce'
import { useSupport } from '../a11y/support'
import type { Video } from '../data/types'
import MicDialog from '../features/voice/MicDialog'
import Icon from '../shared/Icon'
import { AppContext, type DialogName, type VoiceCommand } from './AppContext'
import { AccountDialog, CreateDialog, LoginDialog, NoticesDialog, QuickSettingsDialog, VideoMenu } from './dialogs'
import Header from './Header'
import MainNav from './MainNav'
import SupportBar from './SupportBar'
import { useIsMobile } from './useIsMobile'

// 모든 화면의 공통 틀. 웹은 메뉴가 왼쪽, 휴대폰은 맨 아래에 있다.
export default function AppLayout() {
  const mobile = useIsMobile()
  const { support } = useSupport()
  const { pathname } = useLocation()
  const [dialog, setDialog] = useState<DialogName | null>(null)
  const [loginReason, setLoginReason] = useState('') // 비어 있지 않으면 로그인 안내 창이 열린다
  const [menuVideo, setMenuVideo] = useState<Video | null>(null)
  const [message, setMessage] = useState('')
  const [commands, setCommands] = useState<VoiceCommand[]>([])
  const closeDialog = () => setDialog(null)

  // 영상을 보는 화면은 메뉴를 접고 시작한다. 직접 열고 닫은 것은 다른 화면으로 가면 처음으로 돌아간다.
  const playing = /^\/(watch|live)\/./.test(pathname)
  const [navChoice, setNavChoice] = useState<{ path: string; open: boolean } | null>(null)
  const navOpen = navChoice?.path === pathname ? navChoice.open : !playing

  const toast = useCallback((text: string) => setMessage(text), [])
  const app = useMemo(
    () => ({
      dialog,
      openDialog: setDialog,
      askLogin: setLoginReason,
      openVideoMenu: setMenuVideo,
      toast,
      soon: (name: string) => toast(`${name}: 아직 준비 중입니다.`),
      setCommands,
    }),
    [dialog, toast],
  )
  useEffect(() => {
    if (!message) return
    const timer = setTimeout(() => setMessage(''), 5000)
    return () => clearTimeout(timer)
  }, [message])

  const focus = (id: string) => document.getElementById(id)?.focus()
  const start = pathname === '/start' // 시각 지원 시작 화면은 큰 버튼 3개만 보여 준다

  return (
    <AppContext value={app}>
      <div className="layout">
        <div className="skip">
          <button type="button" onClick={() => setDialog('quick')}>접근성 설정 바로가기</button>
          <button type="button" onClick={() => focus('main')}>본문 바로가기</button>
          {support.visual && !start && <button type="button" onClick={() => focus('mic-bar')}>마이크 바로가기</button>}
        </div>

        {pathname === '/' && <SupportBar mobile={mobile} />}
        {!start && (
          <Header mobile={mobile} navOpen={navOpen} onToggleNav={() => setNavChoice({ path: pathname, open: !navOpen })} />
        )}

        <div className="body">
          {!mobile && !start && navOpen && <MainNav />}
          <main id="main" tabIndex={-1} className={start ? 'main-start' : playing ? 'main-playing' : undefined}>
            <Outlet />
          </main>
        </div>

        <div className="bottom">
          <p className="toast" role="status">{message}</p>
          <div id="page-bottom" />
          {support.visual && !start && (
            <button id="mic-bar" type="button" className="mic-bar" onClick={() => setDialog('mic')}>
              <Icon name="mic" /> 마이크 <span>{commands.length > 0 ? `“${commands[0].phrase}”` : '누르고 말하기'}</span>
            </button>
          )}
          {mobile && !start && !pathname.startsWith('/live/') && <MainNav mobile />}
        </div>
      </div>

      {dialog === 'mic' && <MicDialog commands={commands} onClose={closeDialog} />}
      {dialog === 'quick' && <QuickSettingsDialog onClose={closeDialog} />}
      {dialog === 'create' && <CreateDialog onClose={closeDialog} />}
      {dialog === 'notices' && <NoticesDialog onClose={closeDialog} />}
      {dialog === 'account' && <AccountDialog onClose={closeDialog} />}
      {loginReason && <LoginDialog reason={loginReason} onClose={() => setLoginReason('')} />}
      {menuVideo && <VideoMenu video={menuVideo} onClose={() => setMenuVideo(null)} />}
      <AnnounceRegion />
    </AppContext>
  )
}
