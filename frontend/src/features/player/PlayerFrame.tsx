import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import { announce, AnnounceRegion } from '../../a11y/announce'
import { keyOf, shortcuts, tipOf, type ShortcutId } from '../../a11y/shortcuts'
import { useSupport } from '../../a11y/support'
import { useApp } from '../../app/AppContext'
import { useIsMobile } from '../../app/useIsMobile'
import { spokenTime } from '../../data/format'
import { addressOf, type Video } from '../../data/types'
import Icon, { type IconName } from '../../shared/Icon'
import { CAPTION_COLORS, captionFontOf, captionSizeBy } from './captionStyle'
import HelpDialog from './HelpDialog'
import PlayerMenu, { type MenuItem } from './PlayerMenu'
import PlayerSettings from './PlayerSettings'
import PlayerStats, { debugText } from './PlayerStats'
import type { Player } from './types'
import { useFitCaptions } from './useFitCaptions'
import { usePlayerState } from './usePlayerState'

const HIDE_AFTER = 3000 // 재생 중에 움직임이 없으면 버튼을 숨기는 시간(ms)
const SEEK = 5
const JUMP = 10
const FRAME = 1000 / 30 // 한 장면(ms)
const HOLD = 500 // 영상을 이만큼 누르고 있으면(ms) 떼기 전까지 2배로 보여 준다
// 우리 서버가 다른 사이트에 붙이는 것을 막아 두어(X-Frame-Options) [소스 코드 복사]를 숨긴다. /embed만 열어 주는 배포 설정이 생기면 켠다.
const CAN_EMBED: boolean = false

type Move = (() => void) | undefined
type FrameProps = {
  label: string
  player: Player
  live?: boolean // 라이브는 앞뒤로 옮길 수 없다
  screen?: ReactNode // 영상
  video?: HTMLVideoElement | null // 작은 창으로 보기(PIP)에 쓰는 실제 영상. 예시 영상은 없다
  status: ReactNode // 영상 위에 보이는 글
  overlay?: ReactNode // 영상 위의 카드
  captions: ReactNode
  timeline?: ReactNode
  time: ReactNode
  left?: boolean // 시간을 '지금 / 전체' 대신 '남은 시간 / 전체'로 보는 중
  onTime?: () => void // 시간을 누르면 둘을 바꾼다. 라이브에는 없다
  ended?: boolean // 끝까지 봤다. 재생 버튼이 [다시보기]가 된다
  move?: { previous: Move; next: Move }
  inList?: boolean // 재생목록으로 보는 중. 웹의 일반인 화면은 이때만 [다음 영상] 버튼을 둔다(늘 단축키로 넘길 수 있다)
  options: ReactNode // 설정 버튼 왼쪽에 놓는 자막과 해설 버튼
  captionsOn: boolean
  onToggleCaptions: () => void
  chapter?: ReactNode // 지금 챕터 이름
  onChapter?: (step: 1 | -1) => void
  descriptionOn: boolean
  onToggleDescription: () => void
  hasCaptions: boolean
  places?: 'found' | 'finding' | 'none' // 자막에 말하는 사람의 자리가 있는지, 서버가 아직 찾는 중인지
  soundOnly?: boolean // 소리 자막만 있는 방송. 설정에서 '끄기'와 '소리만'만 고른다
  hasDescription: boolean
  tracks?: Video['tracks'] // 라이브에는 없다
  theater?: boolean
  onToggleTheater?: () => void
  onMinimize?: () => void // 소형 플레이어로 줄인다
  path?: string // 우클릭 메뉴의 [동영상 URL 복사]에 쓰는 이 영상의 주소(pathOf)
  watchLink?: boolean // 다른 사이트에 붙인 화면이면 Audivia에서 여는 링크를 둔다
  loop?: boolean // 우클릭 메뉴의 [연속 재생]. 켜면 끝난 뒤 처음부터 다시 재생한다(WatchPlayer)
  onToggleLoop?: () => void
}

// 시청과 라이브가 함께 쓰는 플레이어의 모양, 버튼, 단축키
export default function PlayerFrame(props: FrameProps) {
  const { player, live = false, move } = props
  const { support, change } = useSupport()
  const mobile = useIsMobile()
  const { openDialog, share } = useApp()
  shortcuts.use() // 다른 탭에서 키를 바꿔도 버튼의 이름표가 따라 바뀐다
  const { paused, muted, volume, currentMs, durationMs } = usePlayerState(player)
  const ref = useRef<HTMLElement>(null)
  const settingsRef = useRef<HTMLButtonElement>(null)
  const captionsRef = useFitCaptions()
  const [real, setReal] = useState(false) // 브라우저의 전체 화면
  const wasReal = useRef(false)
  const [filled, setFilled] = useState(false) // 전체 화면을 쓸 수 없는 곳(아이폰, 다른 페이지 안)에서는 창을 가득 채운다
  const fullscreen = real || filled
  const [settings, setSettings] = useState(false)
  // 작은 창으로 보기(PIP). 브라우저가 지원하고 실제 영상이 있을 때만 버튼을 둔다
  const video = props.video ?? null
  const canPip = video !== null && document.pictureInPictureEnabled && !video.disablePictureInPicture
  const [pip, setPip] = useState(false)
  useEffect(() => {
    if (!video) return
    const on = () => { setPip(true); announce('작은 창으로 보기 켜짐') }
    const off = () => { setPip(false); announce('작은 창으로 보기 꺼짐') }
    video.addEventListener('enterpictureinpicture', on)
    video.addEventListener('leavepictureinpicture', off)
    return () => { video.removeEventListener('enterpictureinpicture', on); video.removeEventListener('leavepictureinpicture', off) }
  }, [video])
  function togglePip() {
    if (!video) return
    if (document.pictureInPictureElement === video) return void document.exitPictureInPicture()
    if (real) void document.exitFullscreen() // 전체 화면에서는 작은 창이 열리지 않는 브라우저가 있다
    video.requestPictureInPicture().catch(() => announce('작은 창으로 볼 수 없습니다.'))
  }
  const [hud, setHud] = useState<{ text: string; icon?: IconName } | null>(null) // 단축키로 바꾼 값을 잠깐 보여 준다. icon은 한가운데에 크게 나온다
  const [jump, setJump] = useState<{ text: string } | null>(null) // 앞뒤로 옮긴 만큼. 재생바의 손잡이 자리에 잠깐 보인다
  const [stats, setStats] = useState(false) // 전문 통계
  const [helping, setHelping] = useState(false) // 재생 문제해결 창
  const [menuAt, setMenuAt] = useState<{ x: number; y: number } | null>(null) // 우클릭 메뉴를 연 자리

  useEffect(() => {
    const update = () => {
      const now = ref.current !== null && document.fullscreenElement === ref.current
      setReal(now)
      // 들어가고 나온 것을 알린다. 들어갔을 때는 플레이어 안의 알림 영역에 쓰는데, 그 영역은 미리 그려 두었다(아래 AnnounceRegion)
      if (now !== wasReal.current) announce(now ? '전체 화면입니다. Esc 키로 끝냅니다.' : '전체 화면을 끝냈습니다.')
      wasReal.current = now
    }
    document.addEventListener('fullscreenchange', update)
    return () => document.removeEventListener('fullscreenchange', update)
  }, [])
  useEffect(() => {
    if (!hud) return
    const timer = setTimeout(() => setHud(null), 1000)
    return () => clearTimeout(timer)
  }, [hud])
  useEffect(() => {
    if (!jump) return
    const timer = setTimeout(() => setJump(null), 1500)
    return () => clearTimeout(timer)
  }, [jump])

  // 기본 화면에서는 보는 동안 버튼을 숨긴다. 멈추거나, 움직이거나, 키보드 초점이 안에 있으면 보인다(player.css).
  // 시각 지원에서는 늘 보인다.
  const [idle, setIdle] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const hidable = !support.visual && !paused && !settings
  function wake() {
    setIdle(false)
    clearTimeout(timer.current)
    if (hidable) timer.current = setTimeout(() => setIdle(true), HIDE_AFTER)
  }
  useEffect(() => {
    wake()
    return () => clearTimeout(timer.current)
  }, [hidable])

  function toggleFullscreen() {
    if (real) return void document.exitFullscreen()
    // 브라우저가 전체 화면을 막으면(누른 것으로 치지 않은 경우 등) 창을 가득 채우는 것으로 대신한다
    if (!filled && document.fullscreenEnabled) return void ref.current!.requestFullscreen().catch(() => setFilled(true))
    setFilled(!filled)
  }
  // 창을 가득 채운 동안에는 맨 위 층(popover)에 올려 다른 것에 가리지 않게 한다
  useLayoutEffect(() => {
    if (!filled) return
    const player = ref.current!
    const focused = document.activeElement as HTMLElement
    player.popover = 'manual'
    player.showPopover()
    focused.focus({ preventScroll: true })
    announce('창을 가득 채웠습니다. Esc 키로 끝냅니다.')
    const onEscape = (event: globalThis.KeyboardEvent) => { if (event.key === 'Escape') setFilled(false) }
    document.addEventListener('keydown', onEscape)
    return () => {
      document.removeEventListener('keydown', onEscape)
      const last = document.activeElement as HTMLElement
      player.hidePopover()
      player.popover = null
      last.focus({ preventScroll: true })
    }
  }, [filled])

  // 자막과 재생 설정은 유튜브처럼 바깥(플레이어 밖이나 영상 화면)을 누르면 닫힌다. 영상 화면을 누른 것은 아래 press가 닫는다.
  useEffect(() => {
    if (!settings) return
    const away = (event: globalThis.PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) setSettings(false)
    }
    document.addEventListener('pointerdown', away)
    return () => document.removeEventListener('pointerdown', away)
  }, [settings])

  // 마우스는 눌러서 멈추고 잇는다. 손가락으로 누르면 버튼이 나오거나 숨고, 멈추는 것은 가운데 버튼으로 한다.
  const touched = useRef(false)
  // 유튜브처럼 영상을 길게 누르고 있으면 2배로 나오고, 떼면 원래 속도로 돌아온다. 손을 떼는 것은 멈추기로 치지 않는다.
  const [fast, setFast] = useState(false)
  const holding = useRef<{ timer?: ReturnType<typeof setTimeout>; rate: number | null; done: boolean }>({ rate: null, done: false })
  function hold(event: PointerEvent) {
    holding.current.done = false
    if (live || support.visual || paused || event.button !== 0 || (event.target as HTMLElement).closest('button, a')) return
    clearTimeout(holding.current.timer)
    holding.current.timer = setTimeout(() => {
      holding.current.rate = player.getState().rate
      player.setRate(2)
      setFast(true)
    }, HOLD)
  }
  function release() {
    clearTimeout(holding.current.timer)
    if (holding.current.rate === null) return
    player.setRate(holding.current.rate)
    holding.current = { rate: null, done: true }
    setFast(false)
  }
  useEffect(() => release, [player])
  function press(event: MouseEvent) {
    if (holding.current.done) return void (holding.current.done = false)
    if ((event.target as HTMLElement).closest('button, a')) return
    if (settings) return setSettings(false)
    if (touched.current && !support.visual) {
      if (hidable && !idle) setIdle(true)
      else wake()
      return
    }
    togglePlay()
    ref.current!.focus({ preventScroll: true })
  }

  // 화면 낭독기에는 text를 알리고, 눈으로는 short를 위쪽에, icon을 한가운데에 잠깐 보여 준다. 시각 지원 화면은 그림 없이 글만 보여 준다.
  function say(text: string, short = text, icon?: IconName) {
    announce(text)
    setHud(support.visual ? { text: short || text } : { text: short, icon })
  }
  // 단축키와 화면 누르기로 재생하고 멈춘 것은 알린다. 버튼으로 누르면 버튼 이름(재생, 일시정지)이 바뀌어 읽히지만,
  // 단축키는 초점이 그대로라 알 수 없다. 전체 화면에서는 버튼이 숨어 있어 더 그렇다.
  function togglePlay() {
    if (player.getState().paused) say('재생', '', 'play')
    else say('일시정지', '', 'pause')
    player.toggle()
  }
  // 단축키와 자막 옵션 창은 화면 위에 따로 여는 창이라 전체 화면에서는 보이지 않는다. 전체 화면을 끝내고 연다.
  function openWindow(name: 'shortcuts' | 'look') {
    if (real) void document.exitFullscreen()
    if (filled) setFilled(false)
    openDialog(name)
  }
  const openShortcuts = () => openWindow('shortcuts')
  function seek(seconds: number) {
    player.seekBy(seconds * 1000)
    const text = `${Math.abs(seconds)}초 ${seconds < 0 ? '뒤로' : '앞으로'} 이동했습니다.`
    const short = `${seconds < 0 ? '−' : '+'}${Math.abs(seconds)}`
    if (support.visual) return say(text, `${short}초`)
    announce(text)
    setJump({ text: short })
  }
  function louder(amount: number) {
    player.changeVolume(amount)
    const percent = `${Math.round(player.getState().volume * 100)}%`
    say(`음량 ${percent}`, percent, amount > 0 ? 'sound' : player.getState().volume === 0 ? 'muted' : 'low')
  }
  function mute() {
    player.setMuted(!muted)
    say(muted ? '음소거를 풀었습니다.' : '음소거했습니다.', '', muted ? 'sound' : 'muted')
  }
  function faster(step: number) {
    const rate = Math.max(0.25, Math.min(2, player.getState().rate + step))
    player.setRate(rate)
    say(`재생 속도 ${rate}배`, `${rate}배`)
  }

  function resizeCaptions(steps: number) {
    const captionSize = captionSizeBy(support.captionSize, steps)
    change({ captionSize })
    say(`자막 크기 ${captionSize}`)
  }

  // 우클릭 메뉴(유튜브와 같은 항목 가운데 우리 서비스에 맞는 것). 브라우저의 메뉴는 열지 않는다(#238, 기본 컨트롤 겹침).
  // 마우스는 누른 자리에, 키보드(Shift+F10, 메뉴 키)는 초점이 있는 버튼 아래에 연다. 손가락으로 길게 누른 것은 열지 않는다.
  function openMenu(at: { x: number; y: number }) {
    if (menuItems.length === 0) return
    setSettings(false)
    wake()
    setMenuAt(at)
  }
  function onContextMenu(event: MouseEvent) {
    event.preventDefault()
    if (menuAt || touched.current) return
    // 플레이어 밖에 초점이 있었으면 플레이어로 옮겨 둔다. 메뉴를 닫으면 여기로 돌아와 단축키를 바로 쓸 수 있다
    if (!ref.current!.contains(document.activeElement)) ref.current!.focus({ preventScroll: true })
    openMenu({ x: event.clientX, y: event.clientY })
  }
  function openMenuByKey(target: HTMLElement) {
    const box = (target === ref.current ? target.querySelector('.screen')! : target).getBoundingClientRect()
    openMenu(target === ref.current ? { x: box.left + box.width / 2, y: box.top + box.height / 2 } : { x: box.left, y: box.bottom })
  }
  async function copyAddress(fromNow: boolean) {
    const seconds = fromNow ? Math.floor(player.getCurrentMs() / 1000) : undefined
    try {
      await navigator.clipboard.writeText(addressOf(props.path!, seconds))
      say(seconds === undefined ? '동영상 주소를 복사했습니다.' : `${spokenTime(seconds)}부터 재생하는 동영상 주소를 복사했습니다.`, '주소를 복사했습니다')
    } catch {
      share(props.path!, seconds) // 복사를 막아 둔 브라우저에서는 공유 창에서 주소를 골라 직접 복사한다
    }
  }
  // 유튜브의 [소스 코드 복사]. 다른 사이트에 붙이면 플레이어만 나온다(/embed)
  async function copyCode() {
    const code = `<iframe width="560" height="315" src="${addressOf(props.path!.replace('/watch/', '/embed/'))}" title="Audivia 영상 플레이어" allow="autoplay; encrypted-media; picture-in-picture; clipboard-write" allowfullscreen></iframe>`
    await copy(code, '소스 코드를 복사했습니다. 다른 사이트에 붙이면 이 영상이 나옵니다.', '소스 코드를 복사했습니다')
  }
  async function copy(text: string, said: string, short: string) {
    try {
      await navigator.clipboard.writeText(text)
      say(said, short)
    } catch {
      say('브라우저가 복사를 막았습니다. 주소창의 권한에서 클립보드를 허용해 주세요.', '복사하지 못했습니다')
    }
  }
  function openHelp() {
    if (real) void document.exitFullscreen()
    if (filled) setFilled(false)
    setHelping(true)
  }
  const menuItems: MenuItem[] = [
    ...(props.onToggleLoop ? [{ name: '연속 재생', icon: 'loop' as const, checked: props.loop ?? false, run: () => {
      props.onToggleLoop!()
      say(props.loop ? '연속 재생 꺼짐' : '연속 재생 켜짐. 영상이 끝나면 처음부터 다시 재생합니다.', props.loop ? '연속 재생 꺼짐' : '연속 재생 켜짐')
    } }] : []),
    ...(!mobile && !support.visual && props.onMinimize ? [{ name: '소형 플레이어', icon: 'mini' as const, run: props.onMinimize }] : []),
    ...(props.path ? [{ name: '동영상 URL 복사', icon: 'link' as const, run: () => void copyAddress(false) }] : []),
    ...(props.path && !live ? [{ name: '현재 시간에 동영상 URL 복사', icon: 'link' as const, run: () => void copyAddress(true) }] : []),
    // 시각 지원의 메뉴는 짧게 둔다. 아래 네 가지는 그림을 보며 쓰는 것이거나 만드는 사람에게 필요한 것이다
    ...(support.visual ? [] : [
      ...(CAN_EMBED && props.path && !live ? [{ name: '소스 코드 복사', icon: 'code' as const, run: () => void copyCode() }] : []),
      { name: '디버그 정보 복사', icon: 'bug' as const, run: () => void copy(debugText({ player, element: video, path: props.path }), '디버그 정보를 복사했습니다.', '디버그 정보를 복사했습니다') },
      { name: '재생 문제해결', icon: 'help' as const, run: openHelp },
      { name: '전문 통계', icon: 'info' as const, run: () => { setStats(!stats); announce(stats ? '전문 통계를 닫았습니다.' : '전문 통계를 플레이어 왼쪽 위에 열었습니다.') } },
    ]),
  ]

  // 처음 값은 유튜브와 같고 설정에서 바꿀 수 있다. 글자 하나로 된 키라서 초점이 플레이어 안에 있을 때만 듣는다(KWCAG 6.1.4).
  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')) {
      event.preventDefault()
      return openMenuByKey(event.target as HTMLElement)
    }
    if (event.metaKey) return
    const target = event.target as HTMLElement
    if (event.key === 'Escape' && settings) {
      setSettings(false)
      settingsRef.current?.focus()
      return
    }
    if (settings) return
    const onButton = target.closest('button, a') !== null
    const onVolume = target.matches('.volume input')
    type Run = (() => void) | false | undefined
    // 사용자가 바꾸거나 끌 수 있는 키(a11y/shortcuts.ts)
    const chosen: Partial<Record<ShortcutId, Run>> = {
      play: togglePlay,
      list: openShortcuts,
      mute,
      captions: props.hasCaptions && props.onToggleCaptions,
      description: props.hasDescription && props.onToggleDescription, // 유튜브에 없는 키. 버튼까지 가지 않고도 해설을 켜고 끈다
      fullscreen: toggleFullscreen,
      theater: !mobile && !fullscreen && props.onToggleTheater,
      mini: !support.visual && props.onMinimize,
      bigger: () => resizeCaptions(1),
      smaller: () => resizeCaptions(-1),
      next: move?.next,
      previous: move?.previous,
      ...(!live && {
        back: () => seek(-JUMP),
        forward: () => seek(JUMP),
        frameBack: paused && (() => player.seekBy(-FRAME)),
        frameForward: paused && (() => player.seekBy(FRAME)),
        slower: () => faster(-0.25),
        faster: () => faster(0.25),
        chapterBack: props.onChapter && (() => props.onChapter!(-1)),
        chapterForward: props.onChapter && (() => props.onChapter!(1)),
      }),
    }
    // 늘 같은 기본 키. 사용자가 고른 키와 겹치면 고른 것이 먼저다
    const fixed: Record<string, Run> = {
      ' ': !onButton && togglePlay,
      ArrowUp: !onVolume && (() => louder(0.05)),
      ArrowDown: !onVolume && (() => louder(-0.05)),
      ...(!live && {
        ArrowLeft: !onVolume && (() => seek(-SEEK)),
        ArrowRight: !onVolume && (() => seek(SEEK)),
        Home: !onVolume && (() => player.seekTo(0)),
      }),
    }
    const jump = !live && !shortcuts.isOff('numbers') && /^\d$/.test(event.key) && (() => player.seekTo((player.getState().durationMs * Number(event.key)) / 10))
    const id = shortcuts.userOf(keyOf(event))
    const run = id && id !== 'numbers' ? chosen[id] : !event.ctrlKey && !event.altKey && (fixed[event.key] || jump)
    if (!run) return
    event.preventDefault()
    wake()
    run()
  }

  // 자막 크기는 글자·버튼 크기와 따로 고르므로 rem이 아니라 px로 정한다
  const style = {
    '--caption-size': `${support.captionSize + (fullscreen ? 8 : 0)}px`,
    '--caption-color': CAPTION_COLORS[support.captionColor],
    '--caption-font': captionFontOf(support.captionFont),
    '--caption-back': `rgb(8 8 8 / ${support.captionBack}%)`,
  } as CSSProperties
  const quiet = muted || volume === 0
  const bubble = fast ? '2배' : jump?.text // 재생바의 손잡이 자리에 보이는 글. 보이는 동안 다른 버튼은 옅어진다

  return (
    <>
      <section
        ref={ref}
        tabIndex={-1}
        className={`player${idle && hidable && !bubble ? ' idle' : ''}${bubble ? ' jumping' : ''}${settings ? ' settings-open' : ''}${filled ? ' filled' : ''}`}
        aria-label={props.label}
        style={style}
        onKeyDown={onKeyDown}
        onBlur={(event) => { if (filled && event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setFilled(false) }} // 가린 곳으로 초점이 가면 끝낸다
        onPointerDown={(event) => { touched.current = event.pointerType === 'touch' }}
        onPointerMove={(event) => { if (event.pointerType !== 'touch') wake() }}
        onPointerLeave={(event) => { if (event.pointerType !== 'touch' && hidable) setIdle(true) }}
        onContextMenu={onContextMenu}
      >
        <div className="screen" onPointerDown={hold} onPointerUp={release} onPointerCancel={release} onPointerLeave={release} onClick={press} onDoubleClick={() => { if (!touched.current) toggleFullscreen() }}>{props.screen}{props.status}</div>
        {mobile && !support.visual && props.onMinimize && <button type="button" className="player-down" aria-label="소형 플레이어로 줄이기" onClick={props.onMinimize}><Icon name="down" /></button>}
        {props.watchLink && <a className="player-text watch-link" href={addressOf(props.path!)} target="_blank" rel="noreferrer">Audivia에서 보기<span className="sr-only"> (새 창)</span></a>}
        {props.overlay}
        {hud?.icon && <div key={hud.icon + hud.text} className="bezel" aria-hidden="true"><Icon name={hud.icon} /></div>}
        {hud?.text && <div className="hud" aria-hidden="true">{hud.text}</div>}
        {stats && !support.visual && <PlayerStats player={player} element={video} path={props.path} onClose={() => { setStats(false); ref.current!.focus({ preventScroll: true }) }} />}
        <AnnounceRegion />{/* 전체 화면에서 바깥의 알림 영역이 읽히지 않을 때를 위해 둔다. 글이 들어오기 전부터 있어야 읽히므로 늘 그려 둔다(announce.tsx) */}
        <div ref={captionsRef} className={support.captionBack === 0 ? 'captions bare' : 'captions'}>{props.captions}</div>
        <div className="player-bar">
          {props.timeline}
          {bubble && durationMs > 0 && <span className="jump-bubble" aria-hidden="true" style={{ '--at': currentMs / durationMs } as CSSProperties}>{bubble}</span>}
          <div className="controls">
            <div className="player-pill play">
              {move && (support.visual || mobile) && <PlayerButton icon="previous" solid label="이전 영상" shortcut={tipOf('previous')} disabled={!move.previous} onClick={() => move.previous?.()} />}
              <PlayerButton icon={!paused ? 'pause' : props.ended ? 'replay' : 'play'} solid={!(paused && props.ended)} label={!paused ? '일시정지' : props.ended ? '다시보기' : '재생'} shortcut={tipOf('play')} onClick={player.toggle} />
              {move && (support.visual || mobile || props.inList) && <PlayerButton icon="next" solid label="다음 영상" shortcut={tipOf('next')} disabled={!move.next} onClick={() => move.next?.()} />}
            </div>
            {!mobile && (
              <div className="player-pill volume">
                <PlayerButton icon={quiet ? 'muted' : volume < 0.5 ? 'low' : 'sound'} label="음소거" shortcut={tipOf('mute')} pressed={muted} onClick={() => player.setMuted(!muted)} />
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={muted ? 0 : Math.round(volume * 100)}
                  onChange={(event) => player.setVolume(Number(event.target.value) / 100)}
                  style={{ '--played': `${muted ? 0 : volume * 100}%` } as CSSProperties}
                  aria-label="음량"
                  aria-valuetext={`${muted ? 0 : Math.round(volume * 100)}%`}
                />
              </div>
            )}
            <div className="player-pill player-time">
              {props.time}
              {/* 시간은 글로 두어 화면 낭독기가 읽고, 누르는 곳은 그 위에 따로 얹는다. 버튼 이름에 시간을 넣으면 1초마다 다시 읽힌다 */}
              {props.onTime && !mobile && !support.visual && <button type="button" className="time-toggle" aria-label="남은 시간으로 보기" aria-pressed={props.left} onClick={props.onTime} />}
            </div>
            {props.chapter && <div className="player-pill chapter-pill">{props.chapter}</div>}
            <div className="player-pill options">
              {props.options}
              <PlayerButton ref={settingsRef} icon="settings" label="자막과 재생 설정" expanded={settings} onClick={() => setSettings(!settings)} />
            </div>
            <div className="player-pill view">
              {!mobile && !support.visual && props.onMinimize && <PlayerButton icon="mini" label="소형 플레이어" shortcut={tipOf('mini')} onClick={props.onMinimize} />}
              {!mobile && !fullscreen && props.onToggleTheater && (
                <PlayerButton icon={props.theater ? 'theaterOff' : 'theater'} label={props.theater ? '기본 보기' : '영화관 모드'} shortcut={tipOf('theater')} onClick={props.onToggleTheater} />
              )}
              {canPip && <PlayerButton icon="pip" label="작은 창으로 보기" pressed={pip} onClick={togglePip} />}
              <PlayerButton icon={fullscreen ? 'fullscreenOff' : 'fullscreen'} label={fullscreen ? '전체 화면 종료' : '전체 화면'} shortcut={tipOf('fullscreen')} onClick={toggleFullscreen} />
            </div>
          </div>
        </div>
        {settings && (
          <PlayerSettings
            player={player}
            live={live}
            captionsOn={props.captionsOn}
            hasCaptions={props.hasCaptions}
            places={props.places}
            soundOnly={props.soundOnly}
            tracks={props.tracks}
            descriptionOn={props.descriptionOn}
            onToggleDescription={props.hasDescription ? props.onToggleDescription : undefined}
            onShortcuts={mobile ? undefined : () => { setSettings(false); settingsRef.current?.focus(); openShortcuts() }} // 창을 닫으면 톱니바퀴로 초점이 돌아온다
            onLook={live && !props.hasCaptions ? undefined : () => { setSettings(false); settingsRef.current?.focus(); openWindow('look') }}
            onClose={() => { setSettings(false); settingsRef.current?.focus() }}
          />
        )}
      </section>
      {menuAt && <PlayerMenu at={menuAt} items={menuItems} onClose={() => setMenuAt(null)} />}
      {helping && <HelpDialog onClose={() => setHelping(false)} />}
    </>
  )
}

type ButtonProps = {
  label: string
  shortcut?: string
  onClick: () => void
  icon?: IconName
  text?: string
  solid?: boolean // 안을 채운 그림
  pressed?: boolean
  expanded?: boolean
  disabled?: boolean
  ref?: React.Ref<HTMLButtonElement>
}

// 단축키는 버튼마다 읽지 않는다(aria-keyshortcuts 없음). 같은 말을 버튼마다 들으면 피곤하므로 [키보드 단축키] 창에 모아 두고, 눈으로는 툴팁에 보인다.
export function PlayerButton({ label, shortcut, onClick, icon, text, solid, pressed, expanded, disabled, ref }: ButtonProps) {
  return (
    <button
      ref={ref}
      type="button"
      className={solid ? 'player-button solid' : 'player-button'}
      aria-label={label}
      aria-pressed={pressed}
      aria-expanded={expanded}
      disabled={disabled}
      onClick={onClick}
    >
      {icon ? <Icon name={icon} /> : <span className="letters">{text}</span>}
      <span className="tip" data-key={shortcut} aria-hidden="true">{label}</span>
    </button>
  )
}
