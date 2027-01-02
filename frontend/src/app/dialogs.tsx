import { Fragment, useRef, useState, type CSSProperties, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { AFTER_FOCUS, announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import Segments from '../a11y/Segments'
import { TEXT_SIZES, THEMES, useSupport, VISUAL_ON } from '../a11y/support'
import Switch from '../a11y/Switch'
import { clock, hueOf } from '../data/format'
import { addressOf, channelPath, pathOf, type Video } from '../data/types'
import type { Privacy } from '../data/mine'
import { ApiError, failureText, leaveService, logOut } from '../data/api'
import { endSession, session } from '../data/session'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { Picture } from '../features/videos/cards'
import { addToQueue, mini, playInMini, watching } from '../features/player/mini'
import Icon, { type IconName } from '../shared/Icon'
import Avatar from '../shared/Avatar'
import { useApp, type MenuOptions } from './AppContext'
import { Explore } from './Guide'
import { useMember } from './useMember'
import { useVisualToggle } from './useVisualToggle'

type Props = { onClose: () => void }
type Menu = Props & { anchor?: HTMLElement }

export function QuickSettingsDialog({ onClose }: Props) {
  const { support, setCaptions, setTextSize, change, toggle } = useSupport()
  const toggleVisual = useVisualToggle()
  const sounds = support.captions && support.captionKind === 'all'
  const rows = [
    { label: '시각 지원', hint: '해설, 큰 글자와 버튼, 마이크', on: support.visual, change: toggleVisual },
    { label: '대사와 소리 자막', hint: '대사와 함께 박수, 물 끓는 소리, 음악도 글자로 보여 줍니다', on: sounds, change: () => setCaptions(sounds ? null : 'all') },
    { label: '고대비', hint: '검은 바탕에 노란 버튼', on: support.highContrast, change: () => toggle('highContrast') },
  ]
  return (
    <Modal title="접근성 빠른 설정" onClose={onClose}>
      {(close) => (
        <>
          <p className="hint">바꾸면 바로 적용되고 이 기기에 저장됩니다.</p>
          {rows.map(({ label, hint, on, change }) => (
            <div key={label} className="setting">
              <span>{label}<small>{hint}</small></span>
              <Switch label={label} checked={on} onChange={change} />
            </div>
          ))}
          <div className="setting">
            <span>글자 크기</span>
            <Segments label="글자 크기" choices={TEXT_SIZES} value={support.textSize} onChange={setTextSize} />
          </div>
          <div className="setting">
            <span>화면 색{support.highContrast && <small>고대비를 켠 동안에는 고대비 색이 나옵니다</small>}</span>
            <Segments label="화면 색" choices={THEMES} value={support.theme} onChange={(theme) => change({ theme })} />
          </div>
          <div className="row">
            <Link to="/settings" className="button" onClick={close}>전체 설정 열기</Link>
            <button type="button" className="button primary" onClick={close}>닫기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

// 홈 맨 위의 보기 지원 줄을 닫으면 뜨는 안내. 다시 켜는 곳을 알려 주고, 바로 되돌릴 수도 있다.
// 닫은 X 버튼은 사라졌으므로, 확인을 누르면 같은 일을 하는 머리글의 [접근성] 버튼으로 초점을 보낸다.
export function BarClosedDialog({ onClose }: Props) {
  const { change } = useSupport()
  const undo = useRef(false)
  function closed() {
    onClose()
    const quick = document.querySelector<HTMLElement>('.top-bar .quick')
    if (!undo.current && quick) quick.focus()
    else document.querySelector<HTMLElement>('.support-bar button')?.focus()
  }
  return (
    <Modal title="보기 지원 줄을 닫았습니다" describedBy="bar-closed-text" onClose={closed}>
      {(close) => (
        <>
          <div id="bar-closed-text">
            <p>시각 지원과 대사와 소리 자막은 맨 위의 [접근성] 버튼에서 언제든 켜고 끌 수 있습니다.</p>
            <p>이 줄을 다시 보려면 설정의 [나머지]에서 [보기 지원 줄]을 켜세요.</p>
          </div>
          <div className="row">
            <button type="button" className="button" onClick={() => { undo.current = true; change({ barClosed: false }); close() }}>다시 보이기</button>
            <button type="button" className="button primary" autoFocus onClick={close}>확인</button>
          </div>
        </>
      )}
    </Modal>
  )
}

// to가 있는 항목은 그 화면으로 간다. 둘 다 크리에이터 스튜디오(#170)로 간다. to가 없으면 「준비 중」을 알린다.
// 이름 아래 한 줄 설명은 Figma v0.7 「만들기 메뉴 — 스튜디오」를 따른다
const CREATE: { name: string; icon: IconName; to?: string; about: string }[] = [
  { name: '영상 올리기', icon: 'upload', to: '/studio/upload', about: 'AI가 해설⁠·⁠자막을 자동으로 만듭니다' },
  { name: '방송하기', icon: 'live', to: '/studio/live', about: '방송 제목을 정하고 OBS로 방송합니다' },
]

export function CreateDialog({ anchor, onClose }: Menu) {
  const { soon } = useApp()
  const navigate = useNavigate()
  return (
    <Modal title="만들기" anchor={anchor} onClose={onClose}>
      {(close) => (
        <>
          <div className="menu">
            {CREATE.map(({ name, icon, to, about }) => (
              <button key={name} type="button" onClick={() => { close(); if (to) navigate(to); else soon(name) }}>
                <Icon name={icon} /><span className="create-item"><span>{name}</span><span className="create-about">{about}</span></span>
              </button>
            ))}
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

// PC에서 시각 지원을 처음 켤 때 한 번만 묻는다. 고르지 않고 닫으면 홈으로 정하고 다시 묻지 않는다.
// 시각 지원을 처음 켤 때 한 번 묻는다. 보기 지원 줄, 빠른 설정, 첫 바로가기 어디서 켜든 같은 기록(start)을 쓰므로 한 곳에서 고르면 다시 묻지 않는다.
// 홈에서 큰 버튼을 고르면 바로 큰 버튼 화면으로 간다. 다른 화면(시청, 설정 등)에서는 보던 것을 끊지 않도록 그 자리에 두고, 알림의 [지금 열기]로 갈 수 있게 한다.
export function StartDialog({ onClose }: Props) {
  const { change } = useSupport()
  const { toast } = useApp()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const choice = useRef<'home' | 'buttons'>('home')
  function closed() {
    change({ start: choice.current })
    onClose()
    if (choice.current === 'home') return void setTimeout(() => toast('홈으로 시작합니다. 큰 버튼은 메뉴의 [시작 화면]에서 언제든 열 수 있습니다.'), AFTER_FOCUS)
    if (pathname === '/') return void navigate('/start')
    setTimeout(() => toast('다음부터 큰 버튼으로 시작합니다.', { label: '지금 열기', run: () => { navigate('/start') } }), AFTER_FOCUS)
  }
  return (
    <Modal title="어떤 화면으로 시작할까요?" describedBy="start-about" onClose={closed}>
      {(close) => (
        <>
          <p id="start-about">{VISUAL_ON}</p>
          <div className="choices described">
            <button type="button" onClick={() => { choice.current = 'home'; close() }}><Icon name="home" /><span>홈으로 시작<small>검색창과 추천 영상이 있는 홈이 나옵니다.</small></span></button>
            <button type="button" onClick={() => { choice.current = 'buttons'; close() }}><Icon name="start" /><span>큰 버튼으로 시작<small>검색, 마이크, 홈, 설정 버튼 네 개만 나옵니다.</small></span></button>
          </div>
          <p className="hint">한 번만 묻습니다. 어느 쪽을 골라도 메뉴의 [시작 화면]으로 큰 버튼을 다시 열 수 있습니다.</p>
        </>
      )}
    </Modal>
  )
}

// 휴대폰에서 여는 [더보기]. 웹에서는 왼쪽 메뉴에 있다.
export function ExploreDialog({ onClose }: Props) {
  return <Modal title="더보기" drawer onClose={onClose}>{(close) => <nav className="guide" aria-label="더보기"><ul role="list"><Explore onMove={close} /></ul></nav>}</Modal>
}

export function LoginDialog({ reason, onClose }: { reason: string } & Props) {
  const { pathname } = useLocation()
  return (
    <Modal title="로그인이 필요합니다" onClose={onClose}>
      {(close) => (
        <>
          <p>{reason} 로그인해 주세요. 로그인하면 보던 화면으로 돌아옵니다. 영상, 해설, 자막은 로그인하지 않아도 쓸 수 있습니다.</p>
          <div className="row">
            <Link to="/login" state={{ from: pathname }} className="button primary" onClick={close}>로그인</Link>
            <button type="button" className="button" onClick={close}>로그인하지 않고 계속 보기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

// 프로필 그림을 누르면 바로 아래에 붙어서 열린다. 모양과 순서는 유튜브의 계정 메뉴를 따르고, 우리에게 없는 것(계정 전환, 언어 등)은 넣지 않는다.
// 시각 지원에서도 자리는 같고, 글자와 누르는 곳만 크다(visual.css).
export function AccountDialog({ anchor, onClose }: Menu) {
  const { name } = useViewer()
  const { support, change } = useSupport()
  const { openDialog, toast } = useApp()
  const navigate = useNavigate()
  const [choosing, setChoosing] = useState(false) // [화면 색]의 다음 쪽
  const themeRef = useRef<HTMLButtonElement>(null)
  const [leaving, setLeaving] = useState(false) // [회원 탈퇴]를 누른 뒤
  const { token, account = '' } = session.get() ?? {}
  const leave = (close: () => void) => {
    if (token) logOut(token).catch(() => {}) // 실패해도 이 기기에서는 로그아웃한다. 토큰은 7일 뒤에 끝난다.
    close(); endSession(); toast('로그아웃했습니다.'); navigate('/')
  }
  if (leaving && token) return <LeaveDialog token={token} onClose={onClose} />
  return (
    <Modal title={name} anchor={anchor} attached onClose={onClose}>
      {(close) => (
        <>
          {choosing ? (
            <div className="menu account-menu">
              <button type="button" autoFocus className="menu-back" onClick={() => { setChoosing(false); setTimeout(() => themeRef.current?.focus()) }}><Icon name="arrow" />화면 색<span className="sr-only">, 계정 메뉴로 돌아가기</span></button>
              <p className="menu-note">이 기기에만 적용됩니다.</p>
              {THEMES.map(({ value, label }) => (
                <button key={value} type="button" className="menu-choice" aria-pressed={support.theme === value} onClick={() => change({ theme: value })}><Icon name="check" />{label}</button>
              ))}
            </div>
          ) : (
            <div className="menu account-menu">
              <div className="account-head">
                <Avatar name={name} />
                <p><b>{name}</b>{OWN_ID.test(account) && <span className="account-id">@{account}</span>}<Link to={channelPath('나')} className="text-link" onClick={close}>내 채널 보기</Link></p>
              </div>
              <hr />
              <button type="button" onClick={() => leave(close)}><Icon name="signOut" />로그아웃</button>
              {token && <button type="button" onClick={() => setLeaving(true)}><Icon name="hide" />회원 탈퇴</button>}
              <hr />
              <Link to="/studio" onClick={close}><Icon name="dashboard" />크리에이터 스튜디오</Link>
              <hr />
              <button ref={themeRef} type="button" onClick={() => setChoosing(true)}><Icon name="moon" />화면 색: {THEMES.find(({ value }) => value === support.theme)!.label}<Icon name="right" /></button>
              <button type="button" onClick={() => { close(); openDialog('shortcuts') }}><Icon name="keyboard" />키보드 단축키</button>
              <hr />
              <Link to="/settings" onClick={close}><Icon name="settings" />설정</Link>
            </div>
          )}
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

// 가입할 때 직접 정한 아이디(docs/interfaces/login.md). 카카오 같은 회사 계정의 번호는 보여 주지 않는다
const OWN_ID = /^[a-z0-9]{4,20}$/

type Item = { name: string; icon: IconName; run: () => void }

// 영상 카드와 시청 화면의 [더보기]. 유튜브처럼 어디에서 열었는지에 따라 항목이 다르다.
// 회원 탈퇴. 서버 계정이 있을 때만 [계정] 창에서 연다.
function LeaveDialog({ token, onClose }: { token: string } & Props) {
  const { toast } = useApp()
  const navigate = useNavigate()
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')
  async function leave(close: () => void) {
    if (sending) return
    setSending(true)
    setProblem('')
    try {
      await leaveService(token)
    } catch (error) {
      setSending(false)
      const status = error instanceof ApiError ? error.status : 0
      setProblem(status === 409 ? '변환 중인 영상이 있습니다. 변환이 끝난 뒤 다시 해 주세요.'
        : status === 401 ? '로그인한 지 오래됐습니다. 로그아웃하고 다시 로그인해 주세요.' : failureText(error))
      return
    }
    close()
    endSession()
    toast('탈퇴했습니다.')
    navigate('/')
  }
  return (
    <Modal title="회원 탈퇴" onClose={onClose}>
      {(close) => (
        <>
          <p>계정, 시청 기록, 동의 기록, 올린 영상을 모두 지웁니다. 되돌릴 수 없습니다.</p>
          {problem && <p role="alert" className="box">{problem}</p>}
          <div className="row">
            <button type="button" className="button" autoFocus onClick={close}>취소</button>
            <button type="button" className="button primary" aria-disabled={sending} onClick={() => void leave(close)}>탈퇴하기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

export function VideoMenu({ video, anchor, options = {}, onClose }: { video: Video; options?: MenuOptions } & Menu) {
  const { saved, hidden, blocked, toggle } = useViewer()
  const { share, saveTo, report, soon, toast } = useApp()
  const { support } = useSupport()
  const { pathname } = useLocation()
  const member = useMember()
  const isSaved = saved.includes(video.video_id)
  const isHidden = hidden.includes(video.video_id)
  const save = () => {
    const change = () => toggle('saved', video.video_id)
    change()
    toast(isSaved ? '나중에 볼 영상에서 뺐습니다.' : '나중에 볼 영상에 담았습니다.', support.visual ? undefined : { label: '실행취소', run: change })
  }
  const hide = () => {
    toggle('hidden', video.video_id)
    if (support.visual || pathname !== '/') toast(isHidden ? '다시 추천합니다.' : '이 영상을 추천하지 않습니다. 설정의 추천 관리에서 되돌릴 수 있습니다.', support.visual ? undefined : { label: '실행취소', run: () => toggle('hidden', video.video_id) })
  }
  const block = () => {
    toggle('blocked', video.channel.name)
    if (pathname !== '/') toast(blocked.includes(video.channel.name) ? `${video.channel.name} 채널을 다시 추천합니다.` : `${video.channel.name} 채널을 추천하지 않습니다. 설정의 추천 관리에서 되돌릴 수 있습니다.`, { label: '실행취소', run: () => toggle('blocked', video.channel.name) })
  }
  function enqueue() {
    const playing = mini.get()?.video ?? watching.get()
    addToQueue(video, playing ?? undefined)
    if (!playing) playInMini(video) // 보던 영상이 없으면 소형 플레이어에서 바로 재생한다
    toast('현재 재생목록에 추가했습니다.')
  }

  const saveItem: Item = { name: isSaved ? '나중에 볼 영상에서 빼기' : '나중에 볼 영상에 담기', icon: 'saved', run: () => member('영상을 담아 두려면', save) }
  const shareItem: Item = { name: '공유', icon: 'share', run: () => share(pathOf(video)) }
  const hideItem: Item = { name: isHidden ? '다시 추천받기' : pathname === '/subscriptions' ? '숨기기' : '관심 없음', icon: 'hide', run: () => member('추천을 바꾸려면', hide) }
  const wrongItem: Item = { name: '틀린 해설·자막 알리기', icon: 'text', run: () => soon('틀린 해설·자막 알리기') }
  const flagItem: Item = { name: '신고', icon: 'flag', run: () => member('신고하려면', () => (video.live ? soon('라이브 신고') : report(video))) }
  const listItem: Item = { name: '재생목록에 저장', icon: 'playlist', run: () => member('재생목록에 저장하려면', () => saveTo(video)) }
  const queueItem: Item = { name: '현재 재생목록에 추가', icon: 'queue', run: enqueue }

  const groups: Item[][] = support.visual ? [[saveItem, shareItem, hideItem, wrongItem, flagItem]]
    : options.own ? [[...(video.live ? [] : [listItem]), wrongItem, flagItem]]
    : [
      [...(video.live ? [] : [queueItem]), saveItem, ...(video.live ? [] : [listItem]), shareItem],
      options.remove ? [{ name: options.remove.label, icon: 'trash', run: options.remove.run }]
        : pathname === '/subscriptions' ? [hideItem]
        : /^\/(channel|library)/.test(pathname) ? []
        : [hideItem, { name: blocked.includes(video.channel.name) ? '채널 다시 추천받기' : '채널 추천 안 함', icon: 'block', run: () => member('추천을 바꾸려면', block) }, flagItem],
    ]
  return (
    <Modal title={video.title} anchor={anchor} onClose={onClose}>
      {(close) => (
        <>
          <div className="menu">
            {groups.filter((group) => group.length > 0).map((group, index) => (
              <Fragment key={index}>
                {index > 0 && <hr />}
                {group.map(({ name, icon, run }) => <button key={name} type="button" onClick={() => { close(); run() }}><Icon name={icon} />{name}</button>)}
              </Fragment>
            ))}
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

const SENDS: { name: string; icon: IconName; to: (address: string) => string }[] = [
  { name: '이메일', icon: 'mail', to: (address) => `mailto:?body=${encodeURIComponent(address)}` },
  { name: 'Facebook', icon: 'share', to: (address) => `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(address)}` },
  { name: 'X', icon: 'share', to: (address) => `https://x.com/intent/post?url=${encodeURIComponent(address)}` },
]

// 주소를 복사하거나 다른 앱으로 보낸다. 보고 있던 시각부터 시작하는 주소도 만들 수 있다.
export function ShareDialog({ path, seconds, onClose }: { path: string; seconds?: number } & Props) {
  const { toast } = useApp()
  const { support } = useSupport()
  const ref = useRef<HTMLInputElement>(null)
  const [note, setNote] = useState('')
  const [fromNow, setFromNow] = useState(false)
  const address = addressOf(path, fromNow ? seconds : undefined)
  async function copy(close: () => void) {
    try {
      await navigator.clipboard.writeText(address)
    } catch {
      // 복사를 막아 둔 브라우저에서는 주소를 골라 두어 직접 복사할 수 있게 한다
      ref.current!.select()
      return setNote('주소를 골라 두었습니다. 복사 키를 눌러 주세요.')
    }
    close()
    toast('주소를 복사했습니다.')
  }
  return (
    <Modal title="공유" onClose={onClose}>
      {(close) => (
        <>
          {!support.visual && (
            <ul role="list" className="share-to">
              {SENDS.map(({ name, icon, to }) => <li key={name}><a href={to(address)} target="_blank" rel="noreferrer"><span><Icon name={icon} /></span>{name}<span className="sr-only"> (새 창)</span></a></li>)}
            </ul>
          )}
          <div className="write share-address">
            <input ref={ref} readOnly value={address} aria-label="공유할 주소" />
            <button type="button" className="button primary" onClick={() => void copy(close)}>복사</button>
          </div>
          {!support.visual && seconds !== undefined && (
            <label className="share-start"><input type="checkbox" checked={fromNow} onChange={(event) => setFromNow(event.target.checked)} />시작 시간 {clock(seconds)}</label>
          )}
          <p role="status" className="hint">{note}</p>
          {support.visual
            ? <button type="button" className="button" onClick={close}>닫기</button>
            : <button type="button" className="icon-button modal-close" aria-label="닫기" onClick={close}><Icon name="close" /></button>}
        </>
      )}
    </Modal>
  )
}

const SmallPicture = ({ video }: { video?: Video }) => (
  <span className="thumbnail" style={video && ({ '--hue': hueOf(video.title) } as CSSProperties)}>{video ? <Picture video={video} /> : <Icon name="playlist" />}</span>
)

const PRIVACIES: Privacy[] = ['비공개', '일부 공개', '공개']

// 재생목록을 고르거나 새로 만들어 담는다
export function SaveDialog({ video, anchor, onClose }: { video: Video } & Menu) {
  const { support } = useSupport()
  const { videos } = useVideos()
  const { playlists, saved, changePlaylists, toggle } = useViewer()
  const { toast } = useApp()
  const [making, setMaking] = useState(false)
  const id = video.video_id
  function flip(name: string, on: boolean, change: () => void) {
    change()
    announce(on ? `${name}에서 뺐습니다.` : `${name}에 저장했습니다.`)
  }
  function make(event: FormEvent<HTMLFormElement>, close: () => void) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const name = String(form.get('name')).trim()
    if (!name) return
    changePlaylists((old) => [...old, { id: `p${Date.now()}`, name, privacy: form.get('privacy') as Privacy, videos: [id] }])
    close()
    toast(`${name}에 저장했습니다.`)
  }
  const rows = [
    { key: 'saved', name: '나중에 볼 영상', privacy: '비공개', first: saved[0], on: saved.includes(id), change: () => toggle('saved', id) },
    ...playlists.map((list) => ({
      key: list.id, name: list.name, privacy: list.privacy, first: list.videos[0], on: list.videos.includes(id),
      change: () => changePlaylists((old) => old.map((item) => (item.id !== list.id ? item : { ...item, videos: item.videos.includes(id) ? item.videos.filter((other) => other !== id) : [...item.videos, id] }))),
    })),
  ]
  return (
    <Modal title={making ? '새 재생목록' : '재생목록에 저장'} anchor={anchor} onClose={onClose}>
      {(close) => (making ? (
        <form className="new-list" onSubmit={(event) => make(event, close)}>
          <label>이름<input name="name" autoFocus required maxLength={150} autoComplete="off" /></label>
          <label>공개 상태<select name="privacy">{PRIVACIES.map((name) => <option key={name}>{name}</option>)}</select></label>
          <div className="row">
            <button type="button" className="button plain" onClick={() => setMaking(false)}>취소</button>
            <button type="submit" className="button primary">만들기</button>
          </div>
        </form>
      ) : (
        <>
          <ul role="list" className="save-lists">
            {rows.map(({ key, name, privacy, first, on, change }) => (
              <li key={key}>
                <label>
                  <input type="checkbox" checked={on} onChange={() => flip(name, on, change)} />
                  {/* 유튜브처럼 목록의 첫 영상 그림을 앞에, 담았는지를 책갈피로 뒤에 보여 준다. 시각 지원은 네모 칸을 그대로 쓴다 */}
                  {!support.visual && <SmallPicture video={videos.find(({ video_id }) => video_id === first)} />}
                  <span>{name}<small>{privacy}</small></span>
                  {!support.visual && <Icon name="saved" />}
                </label>
              </li>
            ))}
          </ul>
          <div className="row">
            <button type="button" className="button" onClick={() => setMaking(true)}><Icon name="plus" />새 재생목록</button>
            <button type="button" className="button plain" onClick={close}>닫기</button>
          </div>
        </>
      ))}
    </Modal>
  )
}

const SHORTCUTS: { name: string; keys: [string, string][] }[] = [
  { name: '재생', keys: [
    ['재생, 일시정지', 'K 또는 스페이스바'], ['10초 뒤로', 'J'], ['10초 앞으로', 'L'], ['5초 뒤로, 앞으로', '← →'], ['이전 영상', 'Shift+P'], ['다음 영상', 'Shift+N'],
    ['이전 장면(멈췄을 때)', ','], ['다음 장면(멈췄을 때)', '.'], ['재생 속도 느리게', 'Shift+, (<)'], ['재생 속도 빠르게', 'Shift+. (>)'], ['영상의 10~90% 위치로', '1~9'], ['영상 처음으로', '0 또는 Home'], ['이전, 다음 챕터', 'Ctrl+← →'], ['누르는 동안 2배로 보기', '영상을 길게 누르기'],
  ] },
  { name: '어디서나', keys: [['마이크', 'Alt+M'], ['이 단축키 목록 보기(플레이어 안에서)', '?'], ['영상 카드의 더보기 메뉴(카드에서)', 'Shift+F10 또는 메뉴 키'], ['영상 메뉴(플레이어 안에서)', 'Shift+F10 또는 메뉴 키']] },
  { name: '일반', keys: [['전체 화면', 'F'], ['영화관 모드, 기본 보기', 'T'], ['소형 플레이어', 'I'], ['작은 창으로 보기(PIP)', '플레이어의 버튼'], ['음량 올리기, 내리기', '↑ ↓'], ['음소거', 'M']] },
  { name: '자막과 해설', keys: [['자막 켜기, 끄기', 'C'], ['해설 켜기, 끄기', 'D'], ['자막 크게', '+'], ['자막 작게', '−']] },
]
export function ShortcutsDialog({ onClose }: Props) {
  return (
    <Modal title="키보드 단축키" onClose={onClose}>
      {(close) => (
        <div className="shortcuts">
          <p className="hint">마이크를 뺀 나머지는 플레이어를 누르거나 Tab으로 들어간 뒤에 쓸 수 있습니다.</p>
          {/* 화면 낭독기의 읽기 모드는 글자 키를 먼저 가져가므로(내레이터 스캔 모드의 K는 다음 링크, F는 다음 입력칸) 쓰는 법을 함께 알린다 */}
          <section className="hint" aria-labelledby="shortcuts-reader">
            <h3 id="shortcuts-reader">화면 낭독기를 쓸 때</h3>
            <p>읽기 모드에서는 단축키가 플레이어에 닿지 않습니다. 내레이터는 Caps Lock+Space로 스캔 모드를 끄고, NVDA는 NVDA+Space로 포커스 모드로 바꾼 뒤 누르세요.</p>
          </section>
          <div tabIndex={0} role="region" aria-label="단축키 목록">
            {SHORTCUTS.map(({ name, keys }) => (
              <section key={name}><h3>{name}</h3><dl>{keys.map(([what, key]) => <div key={what}><dt>{what}</dt><dd>{key}</dd></div>)}</dl></section>
            ))}
          </div>
          <div className="row"><button type="button" className="button" onClick={close}>닫기</button></div>
        </div>
      )}
    </Modal>
  )
}
