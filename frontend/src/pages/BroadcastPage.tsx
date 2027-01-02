import { useCallback, useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type MouseEvent as ReactMouseEvent } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import Switch from '../a11y/Switch'
import { usePage } from '../a11y/usePage'
import LoginNeeded from '../app/LoginNeeded'
import { ApiError, failureText } from '../data/api'
import { CATEGORIES, changeBroadcast, fetchBroadcast, makeNewKey, saveFailure, type Broadcast } from '../data/broadcast'
import { session } from '../data/session'
import { onFailure } from '../data/ViewerProvider'
import DetectionEditor from '../features/broadcast/DetectionEditor'
import EmojiPicker from '../features/live/EmojiPicker'
import { reasonOf, useChat } from '../features/live/useChat'
import { attachHls } from '../features/player/attachHls'
import Icon from '../shared/Icon'
import { createSavedStore } from '../shared/store'
import HashtagInput from '../studio/HashtagInput'
import { Loading, Message } from './WatchPage'

const EVERY = 5000 // 방송이 시작됐는지 묻는 간격(docs/interfaces/live-studio.md)
const STATES = {
  off: { name: '방송 전', text: 'OBS에 서버 주소와 스트림 키를 넣고 [방송 시작]을 누르세요. 누르면 바로 공개돼요.' },
  preparing: { name: '준비 중', text: '송출을 받았어요. 약 30초 뒤에 시청자에게 보여요.' },
  on: { name: '방송 중', text: '시청자에게 보이고 있어요. 끝내려면 OBS에서 [방송 중단]을 누르세요.' },
}

// 스트리머가 방송을 준비하는 화면. 스튜디오 틀 안에 나온다(studio/LivePrepPage.tsx). 방송은 OBS에서 시작하고 끝낸다(#170).
export default function BroadcastPage() {
  const token = session.use()?.token
  if (!token) return <LoginNeeded name="방송하기" icon="live" title="로그인하고 방송을 시작하세요" text="로그인하면 OBS에 넣을 송출 키를 받을 수 있어요." />
  return <Load key={token} token={token} />
}

function Load({ token }: { token: string }) {
  const [data, setData] = useState<Broadcast | null>(null)
  const [failed, setFailed] = useState('') // 'forbidden'이거나, 받지 못했을 때 보여 줄 말
  const load = useCallback(() => {
    setFailed('')
    fetchBroadcast(token).then(setData, (error) => {
      onFailure(error)
      setFailed(error instanceof ApiError && error.status === 403 ? 'forbidden' : failureText(error))
    })
  }, [token])
  useEffect(load, [load])
  if (failed === 'forbidden') return <Forbidden />
  if (failed) return <Message title="방송 설정을 불러오지 못했어요" text={failed} onRetry={load} />
  if (!data) return <Loading title="방송 설정을 불러오고 있어요" />
  return <Studio token={token} data={data} onData={setData} />
}

function Forbidden() {
  const titleRef = usePage('방송하기')
  return (
    <div className="login-needed">
      <h1 ref={titleRef} tabIndex={-1}>체험 계정으로는 방송할 수 없어요</h1>
      <p>내 계정을 만들거나 다른 계정으로 로그인해 주세요.</p>
      <Link to="/signup" className="button outline">회원가입</Link>
    </div>
  )
}

type Tab = 'stream' | 'stats' | 'health' | 'area'
const TABS: [Tab, string][] = [['stream', '스트림 설정'], ['stats', '분석'], ['health', '스트림 상태'], ['area', '탐지 영역']]
// 미리보기에 방송 화면이 없을 때 보여 줄 말(유튜브: 「인코더를 연결하여 라이브 스트리밍 시작」)
const EMPTY = {
  off: ['OBS를 연결하여 라이브 스트리밍 시작', '스트림 키를 복사하여 OBS에 붙여 넣은 뒤 [방송 시작]을 누르세요.'],
  preparing: ['송출을 받았어요. 곧 화면이 나와요', '시청자에게는 약 30초 뒤에 보여요.'],
  on: ['방송 중이에요', '미리보기를 불러오지 못했어요. 시청 화면에서 확인해 주세요.'],
}
// 스트림 상태 탭의 메시지(유튜브: 「데이터 없음」 등)
const HEALTH = {
  off: ['데이터 없음', '지금 이 방송의 데이터를 받고 있지 않아요. OBS에서 방송 중인지, 스트림 키가 맞는지 확인해 주세요.'],
  preparing: ['송출 받는 중', '송출을 받았어요. 시청자에게 보이기까지 약 30초 걸려요.'],
  on: ['좋음', '시청자에게 보이고 있어요.'],
}
const LATENCY = [
  ['normal', '기본 지연 시간', '화질이 가장 좋아요. 채팅과 소통이 적은 방송에 맞아요.'],
  ['low', '짧은 지연 시간', '대부분의 방송에 맞아요.'],
  ['ultra', '매우 짧은 지연 시간', '시청자와 바로 주고받을 때 맞아요. 끊김이 늘 수 있어요.'],
] as const
const DELAYS = ['없음', '30초', '1분']
const METRICS = [['viewers', '동시 시청자 수'], ['chat', '채팅 참여율'], ['views', '조회수']] as const

// 서버에 아직 없는 설정. 화면은 유튜브와 같게 두고, 이 기기에만 저장한다(서버 API가 생기면 옮긴다)
const local = createSavedStore('audivia.live-local', {
  latency: 'low' as (typeof LATENCY)[number][0],
  dvr: true,
  delay: '없음',
  replayUnlisted: false,
  vertical: 'canvas' as 'canvas' | 'encoder' | 'off',
  tags: [] as string[],
  adult: false,
  promo: false,
  who: 'all' as 'all' | 'subscribers' | 'approved',
  slow: false,
  stamps: false,
  reactions: true,
  chatView: 'top' as 'top' | 'all',
})
type Local = ReturnType<typeof local.get>
const setLocal = <K extends keyof Local>(key: K, value: Local[K]) => local.set({ ...local.get(), [key]: value })

// 방송한 시간. 한 시간이 넘으면 시:분:초로 적는다
function clock(ms: number) {
  const all = Math.max(0, Math.floor(ms / 1000))
  const two = (value: number) => String(value).padStart(2, '0')
  const hours = Math.floor(all / 3600)
  return `${hours ? `${hours}:${two(Math.floor(all / 60) % 60)}` : Math.floor(all / 60)}:${two(all % 60)}`
}
const hhmm = (at: number) => new Date(at).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false })
const soon = (name: string) => announce(`${name}은 아직 준비 중이에요.`)

// 복사한 뒤 2초 동안 버튼 글자를 「복사했어요」로 바꾼다(화면 읽기 프로그램에는 따로 알린다)
function useCopy() {
  const [done, setDone] = useState('')
  const timer = useRef(0)
  useEffect(() => () => clearTimeout(timer.current), [])
  async function copy(text: string, name: string) {
    try {
      await navigator.clipboard.writeText(text)
      announce(`${name} 복사했어요.`)
      setDone(name)
      clearTimeout(timer.current)
      timer.current = window.setTimeout(() => setDone(''), 2000)
    } catch {
      announce('복사하지 못했어요. 브라우저에서 복사를 허용해 주세요.')
    }
  }
  return { done, copy }
}

// 「이 기기에만 저장」 표시. 서버에 아직 없는 설정에 붙인다
const Here = () => <span className="bc-here">이 기기에만 저장</span>
const Soon = () => <span className="bc-here">준비 중</span>

// 유튜브 스튜디오 「실시간 스트리밍」 화면(2027-01-02 상균 님 계정에서 직접 봄)을 그대로 따른다.
// 위 줄 → 미리보기 카드 · 세로 캔버스 카드 → 안내 줄 → 탭(스트림 설정 · 분석 · 스트림 상태, 우리만 있는 탐지 영역). 오른쪽: 실시간 채팅.
// 좁은 화면에서는 채팅이 안내 줄 바로 아래에 정한 높이로 온다(Tab 순서와 같다).
function Studio({ token, data, onData }: { token: string; data: Broadcast; onData: (change: (old: Broadcast | null) => Broadcast | null) => void }) {
  const titleRef = usePage('방송하기')
  const { state, live } = data
  const { name, text } = STATES[state]
  const [tab, setTab] = useState<Tab>('stream')
  const [dialog, setDialog] = useState<null | 'software' | 'key' | 'info'>(null)
  const [menu, setMenu] = useState<null | { kind: 'key' | 'vertical'; anchor: HTMLElement }>(null)
  const { done, copy } = useCopy()
  const onAir = state === 'on' && live ? live : null
  // 분석 그래프와 스트림 상태 기록. 서버가 지난 값을 주지 않아 이 화면을 연 뒤부터 모은다
  const [samples, setSamples] = useState<{ at: number; viewers: number }[]>([])
  const [log, setLog] = useState<{ at: number; state: Broadcast['state'] }[]>(() => [{ at: Date.now(), state }])

  const changes = useRef(0) // 끝난 저장의 수. 저장보다 먼저 물은 답은 옛것이라 버린다

  // 적고 있는 내용을 덮어쓰지 않게 방송 상태만 받는다.
  useEffect(() => {
    let current = true
    let timer = 0
    const next = () => { timer = window.setTimeout(look, EVERY) }
    async function look() {
      const asked = changes.current
      try {
        const { state, live } = await fetchBroadcast(token)
        if (current && asked === changes.current) onData((old) => old && { ...old, state, live })
      } catch (error) {
        if (current) onFailure(error)
      }
      if (current) next()
    }
    next()
    return () => { current = false; clearTimeout(timer) }
  }, [token, onData])
  const [told, setTold] = useState(state)
  useEffect(() => {
    if (state === told) return
    setTold(state)
    setLog((old) => [...old, { at: Date.now(), state }].slice(-20))
    announce(`${STATES[state].name}. ${state === 'off' ? '방송이 끝났어요.' : STATES[state].text}`)
  }, [state, told])
  const viewers = onAir?.viewer_count
  useEffect(() => {
    if (viewers === undefined) return
    setSamples((old) => [...old, { at: Date.now(), viewers }].slice(-120))
  }, [viewers, data])

  // 바꾼 것을 저장하고, 실패하면 까닭을 돌려준다. 다른 저장과 겹쳐도 되돌아가지 않게 바꾼 칸만 받는다.
  async function change(run: () => Promise<Broadcast>, mine: (keyof Broadcast)[]) {
    try {
      const next = await run()
      changes.current += 1
      onData((old) => old && { ...old, ...Object.fromEntries(mine.map((key) => [key, next[key]])) })
      return ''
    } catch (error) {
      onFailure(error)
      return saveFailure(error)
    }
  }

  const tabIds = useId()
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({})
  // 탭은 화살표 키로 옮긴다(WAI-ARIA 탭 방식). Tab 키는 고른 탭의 내용으로 간다
  function moveTab(event: KeyboardEvent<HTMLDivElement>) {
    const at = TABS.findIndex(([id]) => id === tab)
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: TABS.length - 1 }[event.key]
    if (to === undefined) return
    event.preventDefault()
    const next = TABS[(to + TABS.length) % TABS.length][0]
    setTab(next)
    tabRefs.current[next]?.focus()
  }
  const share = () => onAir ? void copy(`${location.origin}${location.pathname}#/live/${onAir.live_id}`, '시청 주소를') : announce('방송 중에만 공유할 수 있어요.')

  return (
    <div className="st-page bc">
      <div className="st-head bc-head">
        <h1 ref={titleRef} tabIndex={-1}>방송하기</h1>
        <div className="bc-head-actions">
          {onAir && <p className="bc-onair"><span className="bc-live">라이브</span><Elapsed since={onAir.started_at} /></p>}
          <button type="button" className="bc-icon" aria-label="하이라이트 만들기 (준비 중)" title="하이라이트 만들기 · 준비 중" aria-disabled="true" onClick={() => soon('하이라이트 만들기')}><Icon name="star" /></button>
          <button type="button" className="bc-icon" aria-label="스트림 마커 추가 (준비 중)" title="스트림 마커 추가 · 준비 중" aria-disabled="true" onClick={() => soon('스트림 마커 추가')}><Icon name="flag" /></button>
          <button type="button" className="bc-icon" aria-label={onAir ? (done === '시청 주소를' ? '시청 주소를 복사했어요' : '공유: 시청 주소 복사') : '공유 (방송 중에만)'} title={onAir ? '공유: 시청 주소 복사' : '공유 · 방송 중에만'} aria-disabled={!onAir || undefined} onClick={share}><Icon name="share" /></button>
        </div>
      </div>

      <div className="bc-top">
        <section className="bc-preview" aria-label="방송 미리보기">
          <div className="bc-preview-bar">
            <span className={`bc-badge ${state}`}>{state === 'off' ? '데이터 없음' : name}</span>
            <div className="bc-preview-key">
              <button type="button" className="bc-chip" aria-haspopup="dialog" aria-label="스트림 키 고르기, 지금 기본 스트림 키" onClick={(event) => setMenu({ kind: 'key', anchor: event.currentTarget })}><span className="bc-key-label">키: 기본 스트림 키(RTMP)</span><span className="bc-key-short">키</span><Icon name="down" /></button>
              <button type="button" className="bc-chip bc-chip-icon" aria-label="스트림 키 재설정" title="스트림 키 재설정" onClick={() => setDialog('key')}><Icon name="replay" /></button>
              <button type="button" className="bc-chip" onClick={() => void copy(data.stream_key, '스트림 키를')}>{done === '스트림 키를' ? '복사했어요' : '키 복사'}<span className="sr-only">: 스트림 키</span></button>
            </div>
          </div>
          {onAir?.playback_url
            ? <Preview url={onAir.playback_url} />
            : (
              <div className="bc-preview-empty">
                <p className="bc-preview-title">{EMPTY[state][0]}</p>
                <p>{EMPTY[state][1]}</p>
                {state === 'off' && <button type="button" className="bc-chip bc-chip-big" onClick={() => setDialog('software')}>스트리밍 소프트웨어 추천</button>}
              </div>
            )}
        </section>
        <Vertical onMenu={(anchor) => setMenu({ kind: 'vertical', anchor })} />
      </div>

      <p className={`bc-notice ${state}`}><i aria-hidden="true" />{text}</p>

      <Chat live={onAir} />

      <div className="bc-tabs">
        <div className="bc-tablist" role="tablist" aria-label="방송 설정" onKeyDown={moveTab}>
          {TABS.map(([id, label]) => (
            <button key={id} ref={(element) => { tabRefs.current[id] = element }} type="button" role="tab" id={`${tabIds}-${id}`} aria-controls={`${tabIds}-${id}-panel`} aria-selected={tab === id} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)}>{label}</button>
          ))}
        </div>
        {/* 고르지 않은 탭도 지우지 않고 숨긴다. 탐지 영역에서 그리던 것이 사라지지 않게 한다 */}
        <div role="tabpanel" id={`${tabIds}-stream-panel`} aria-labelledby={`${tabIds}-stream`} hidden={tab !== 'stream'} className="bc-panel bc-stream">
          <StreamSettings data={data} done={done} onCopy={copy} onEdit={() => setDialog('info')} onReplay={(save_replay) => change(() => changeBroadcast(token, { save_replay }), ['save_replay'])} />
        </div>
        <div role="tabpanel" id={`${tabIds}-stats-panel`} aria-labelledby={`${tabIds}-stats`} hidden={tab !== 'stats'} className="bc-panel">
          <Stats viewers={viewers} samples={samples} />
        </div>
        <div role="tabpanel" id={`${tabIds}-health-panel`} aria-labelledby={`${tabIds}-health`} hidden={tab !== 'health'} className="bc-panel">
          <Health state={state} log={log} />
        </div>
        <div role="tabpanel" id={`${tabIds}-area-panel`} aria-labelledby={`${tabIds}-area`} hidden={tab !== 'area'} className="bc-panel">
          <p className="bc-panel-sub">AI가 장면 해설을 만들 때 특히 살필 자리를 정해 둬요. 저장하면 다음 방송에도 그대로 쓰고, 방송 중에도 고칠 수 있어요. 정하지 않아도 해설은 만들어져요.</p>
          <DetectionEditor saved={data.detection} liveUrl={state === 'on' ? live?.playback_url ?? null : null} onSave={(detection) => change(() => changeBroadcast(token, { detection }), ['detection'])} />
        </div>
      </div>

      {menu?.kind === 'key' && (
        <Modal title="스트림 키 고르기" anchor={menu.anchor} onClose={() => setMenu(null)}>
          {(close) => (
            <div className="menu bc-menu">
              <button type="button" onClick={() => { close(); setDialog('key') }}>새 스트림 키 만들기</button>
              <button type="button" aria-disabled="true" onClick={() => soon('스트림 키 관리')}>스트림 키 관리<Soon /></button>
              <button type="button" aria-current="true" onClick={close}>기본 스트림 키(RTMP)<span className="bc-menu-state">지금 쓰는 키</span></button>
            </div>
          )}
        </Modal>
      )}
      {menu?.kind === 'vertical' && <VerticalMenu anchor={menu.anchor} onClose={() => setMenu(null)} />}
      {dialog === 'software' && <Software onClose={() => setDialog(null)} />}
      {dialog === 'key' && <NewKey live={state !== 'off'} onClose={() => setDialog(null)} onNewKey={() => change(() => makeNewKey(token), ['stream_key', 'state', 'live'])} />}
      {dialog === 'info' && <Info data={data} onClose={() => setDialog(null)} onSave={(info) => change(() => changeBroadcast(token, info), ['title', 'description', 'category', 'live'])} />}
    </div>
  )
}

// 세로 캔버스(유튜브): 가로 방송을 잘라 세로 화면용으로도 내보낸다. 서버에 아직 없어 고른 것만 이 기기에 둔다
const VERTICAL = { canvas: '세로 캔버스', encoder: '인코더', off: '세로형 스트림 사용 중지' }
function Vertical({ onMenu }: { onMenu: (anchor: HTMLElement) => void }) {
  const { vertical } = local.use()
  return (
    <section className="bc-vertical" aria-label="세로 캔버스">
      <button type="button" className="bc-chip" aria-haspopup="dialog" onClick={(event) => onMenu(event.currentTarget)}>{VERTICAL[vertical]}<Icon name="down" /></button>
      <p>{vertical === 'off' ? '세로형 스트림을 쓰지 않아요.' : '가로형 스트림을 잘라 세로형 스트림으로 만들어요.'}</p>
      <p className="bc-vertical-soon">준비 중 · 이 기기에만 저장</p>
      <button type="button" className="bc-chip" aria-disabled="true" onClick={() => soon('레이아웃 수정')}>레이아웃 수정</button>
    </section>
  )
}
function VerticalMenu({ anchor, onClose }: { anchor: HTMLElement; onClose: () => void }) {
  const { vertical } = local.use()
  return (
    <Modal title="세로형 스트림 고르기" anchor={anchor} onClose={onClose}>
      {(close) => (
        <div className="menu bc-menu">
          {(Object.keys(VERTICAL) as (keyof typeof VERTICAL)[]).map((key) => (
            <button key={key} type="button" aria-current={vertical === key || undefined} onClick={() => { setLocal('vertical', key); close(); announce(`${VERTICAL[key]}. 이 기기에만 저장했어요.`) }}>
              {vertical === key ? <Icon name="check" /> : <span className="bc-menu-gap" />}{VERTICAL[key]}
            </button>
          ))}
        </div>
      )}
    </Modal>
  )
}

// 스트림 설정 탭(유튜브): 왼쪽 스트림 URL · 스트림 지연 시간, 오른쪽 방송 정보 카드 · 추가 설정
function StreamSettings({ data, done, onCopy, onEdit, onReplay }: { data: Broadcast; done: string; onCopy: (text: string, name: string) => void; onEdit: () => void; onReplay: (save: boolean) => Promise<string> }) {
  const settings = local.use()
  const [why, setWhy] = useState(false)
  const latencyName = useId()
  return (
    <>
      <div>
        <h2 className="bc-panel-title">스트림 URL</h2>
        <div className="bc-url">
          <div className="bc-url-field">
            <span className="bc-url-label">스트림 URL</span>
            <span className="bc-url-value">{LOCK}<span>{data.server_url}</span></span>
          </div>
          <button type="button" className="button st-outline" onClick={() => onCopy(data.server_url, '스트림 URL을')}>{done === '스트림 URL을' ? '복사했어요' : '복사'}<span className="sr-only">: 스트림 URL</span></button>
        </div>
        <div className="bc-url">
          <div className="bc-url-field bc-url-off">
            <span className="bc-url-label">백업 서버 URL</span>
            <span className="bc-url-value">{LOCK}<span>없음 · 백업 서버 준비 중</span></span>
          </div>
          <button type="button" className="button st-outline" aria-disabled="true" onClick={() => soon('백업 서버')}>복사<span className="sr-only">: 백업 서버 URL (준비 중)</span></button>
        </div>
        <p className="bc-url-hint">OBS의 [서버] 칸에 스트림 URL을, [스트림 키] 칸에 미리보기 위쪽의 키를 넣어요. 우리 서버는 RTMP로만 받아요.</p>

        <div className="bc-latency-head">
          <h2 className="bc-panel-title" id={latencyName}>스트림 지연 시간</h2>
          <button type="button" className="bc-help" aria-expanded={why} aria-label="스트림 지연 시간이란" onClick={() => setWhy(!why)}><Icon name="help" /></button>
          <Here />
        </div>
        {why && <p className="bc-why">카메라가 찍은 때와 시청자에게 보이는 때의 차이예요. 기본은 화질이 가장 좋고, 짧을수록 시청자와 바로 주고받기 좋지만 끊김이 늘 수 있어요.</p>}
        <div role="radiogroup" aria-labelledby={latencyName} className="bc-radios">
          {LATENCY.map(([value, label, hint]) => (
            <label key={value} className="bc-radio">
              <input type="radio" name="latency" checked={settings.latency === value} onChange={() => { setLocal('latency', value); announce(`${label}. 이 기기에만 저장했어요.`) }} />
              <span>{label}<small>{hint}</small></span>
            </label>
          ))}
        </div>
      </div>
      <div>
        <div className="bc-info">
          <div className="bc-info-head">
            <h2 className="bc-panel-title">방송 정보</h2>
            <button type="button" className="button st-outline" onClick={onEdit}>수정<span className="sr-only">: 방송 정보</span></button>
          </div>
          <dl>
            <div><dt>제목</dt><dd>{data.title || '-'}</dd></div>
            <div><dt>카테고리</dt><dd>{data.category || '-'}</dd></div>
            <div><dt>공개 설정</dt><dd>누구나 (공개)</dd></div>
            <div className="bc-info-pair">
              <div><dt>대기 중인 시청자</dt><dd>{(data.live?.viewer_count ?? 0).toLocaleString('ko-KR')}</dd></div>
              <div><dt>좋아요 수</dt><dd>- <Soon /></dd></div>
            </div>
          </dl>
        </div>
        <h2 className="bc-panel-title bc-more-title">추가 설정</h2>
        <p className="bc-more-sub">「이 기기에만 저장」은 서버에 아직 없는 설정이라 이 브라우저에만 남아요.</p>
        <div className="bc-more-list">
          <MoreSwitch title="DVR 사용" hint="시청자가 방송을 뒤로 돌려 볼 수 있어요." checked={settings.dvr} onChange={() => setLocal('dvr', !settings.dvr)} />
          <div className="bc-more">
            <div><span className="bc-more-name"><label htmlFor="live-delay"><b>지연 시간 추가</b></label><Here /></span><p className="st-hint">시청자에게 일부러 늦게 보여 줘요. 실수를 가릴 시간이 생겨요.</p></div>
            <select id="live-delay" className="st-input bc-select" value={settings.delay} onChange={(event) => { setLocal('delay', event.target.value); announce(`지연 시간 추가 ${event.target.value}. 이 기기에만 저장했어요.`) }}>{DELAYS.map((value) => <option key={value}>{value}</option>)}</select>
          </div>
          <div className="bc-more">
            <div><b>자막</b><p className="st-hint">AI 실시간 자막이 모든 방송에 자동으로 붙어요. 켜고 끄는 것은 시청자가 정해요.</p></div>
            <span className="bc-fixed">항상 켜짐</span>
          </div>
          <Replay saved={data.save_replay} onChange={onReplay} />
          <MoreSwitch title="방송 종료 후 다시보기 일부 공개" hint="링크가 있는 사람만 다시보기를 볼 수 있어요." checked={settings.replayUnlisted} onChange={() => setLocal('replayUnlisted', !settings.replayUnlisted)} />
        </div>
      </div>
    </>
  )
}

function MoreSwitch({ title, hint, checked, onChange }: { title: string; hint: string; checked: boolean; onChange: () => void }) {
  // 마지막 두 낱말과 배지를 붙여 둬서, 제목이 두 줄이 돼도 배지가 혼자 아랫줄로 내려가지 않게 한다
  const words = title.split(' ')
  const cut = words.length > 2 ? title.length - words.slice(-2).join(' ').length : 0
  const head = title.slice(0, cut)
  const last = title.slice(cut)
  return (
    <div className="bc-more">
      <div><span className="bc-more-name"><b>{head}</b><span className="bc-nowrap"><b>{last}</b><Here /></span></span><p className="st-hint">{hint}</p></div>
      <Switch label={title} checked={checked} onChange={() => { onChange(); announce(`${title} ${checked ? '끔' : '켬'}. 이 기기에만 저장했어요.`) }} />
    </div>
  )
}

// 추가 설정의 다시보기(서버에 저장). 유튜브처럼 스위치를 누르면 바로 저장한다
function Replay({ saved, onChange }: { saved: boolean; onChange: (save: boolean) => Promise<string> }) {
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  async function flip() {
    if (busy) return
    setBusy(true)
    const problem = await onChange(!saved)
    setBusy(false)
    setNote(problem)
    announce(problem || (saved ? '다시보기를 남기지 않아요.' : '방송이 끝나면 다시보기로 남겨요.'))
  }
  return (
    <div className="bc-more">
      <div><b>방송이 끝나면 다시보기로 남기기</b><p className="st-hint">끝나고 1~2분 뒤 내 영상에 올라가요.</p>{note && <p className="field-error bc-more-note">{note}</p>}</div>
      <Switch label="방송이 끝나면 다시보기로 남기기" checked={saved} onChange={() => void flip()} />
    </div>
  )
}

// 분석 탭(유튜브): 숫자 4개와 그래프. 동시 시청자 수만 서버가 주고, 그래프는 이 화면을 연 뒤부터 5초마다 모은 값이다
function Stats({ viewers, samples }: { viewers?: number; samples: { at: number; viewers: number }[] }) {
  const [metric, setMetric] = useState<(typeof METRICS)[number][0]>('viewers')
  const top = Math.max(4, ...samples.map((sample) => sample.viewers))
  const W = 600
  const H = 160
  const points = samples.map((sample, index) => `${samples.length === 1 ? W : (index / (samples.length - 1)) * W},${H - (sample.viewers / top) * H}`).join(' ')
  const ready = metric === 'viewers' && samples.length > 0
  return (
    <>
      <dl className="bc-numbers">
        <div><dt>동시 시청자 수</dt><dd>{viewers === undefined ? '-' : viewers.toLocaleString('ko-KR')}</dd></div>
        <div><dt>채팅 참여율</dt><dd>- <Soon /></dd></div>
        <div><dt>조회수</dt><dd>- <Soon /></dd></div>
        <div><dt>평균 시청 지속 시간</dt><dd>- <Soon /></dd></div>
      </dl>
      <div className="bc-chart-head">
        <p className="st-hint">{metric === 'viewers' ? '이 화면을 연 뒤부터 5초마다 모은 값이에요.' : '서버에서 아직 이 값을 주지 않아요.'}</p>
        <select className="st-input bc-select" aria-label="그래프에 볼 값" value={metric} onChange={(event) => setMetric(event.target.value as typeof metric)}>{METRICS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
      </div>
      <figure className="bc-chart">
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={ready ? `동시 시청자 수 그래프. 가장 많을 때 ${top.toLocaleString('ko-KR')}명, 지금 ${(viewers ?? 0).toLocaleString('ko-KR')}명` : '그래프에 보일 값이 아직 없어요'}>
          {[0.25, 0.5, 0.75].map((line) => <line key={line} x1="0" x2={W} y1={H * line} y2={H * line} className="bc-chart-grid" />)}
          {ready && <polyline points={points} className="bc-chart-line" />}
        </svg>
        {!ready && <figcaption>{metric === 'viewers' ? '방송을 시작하면 그래프가 그려져요.' : '준비 중이에요.'}</figcaption>}
        {ready && <figcaption className="bc-chart-axis"><span>{hhmm(samples[0].at)}</span><span>{hhmm(samples.at(-1)!.at)}</span></figcaption>}
        {ready && <div className="bc-chart-y" aria-hidden="true"><span>{top.toLocaleString('ko-KR')}</span><span>0</span></div>}
      </figure>
    </>
  )
}

// 스트림 상태 탭(유튜브): 왼쪽 지금 상태, 오른쪽 메시지(시각 · 제목 · 설명)
function Health({ state, log }: { state: Broadcast['state']; log: { at: number; state: Broadcast['state'] }[] }) {
  return (
    <div className="bc-health">
      <div>
        <h2 className="bc-panel-title">스트림 상태</h2>
        <p className={`bc-health-now ${state}`}><i aria-hidden="true" />{HEALTH[state][0]}</p>
      </div>
      <div>
        <h2 className="bc-panel-title">메시지</h2>
        <ol className="bc-health-log">
          {log.toReversed().map((item) => (
            <li key={item.at}><time>{hhmm(item.at)}</time><div><b>{HEALTH[item.state][0]}</b><p>{HEALTH[item.state][1]}</p></div></li>
          ))}
        </ol>
      </div>
    </div>
  )
}

// 방송 시간. 1초마다 바뀌지만 화면 읽기 프로그램이 매초 읽지 않게 알림 영역으로 두지 않는다
function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return <time dateTime={since}>{clock(now - Date.parse(since))}</time>
}

// 내 방송 미리보기. 내 목소리가 겹쳐 들리지 않게 소리는 끈다(유튜브 스튜디오와 같다)
function Preview({ url }: { url: string }) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const video = videoRef.current!
    const stop = new AbortController()
    const fail = () => setFailed(true)
    setFailed(false)
    attachHls(video, url)(stop.signal, fail, () => {}).then(() => video.play()).catch(fail)
    return () => stop.abort()
  }, [url])
  return (
    <>
      <video ref={videoRef} className="bc-video" muted playsInline aria-label="내 방송 화면, 소리 꺼짐" />
      {failed && <p className="bc-preview-fail">미리보기를 불러오지 못했어요. 방송은 그대로 나가고 있어요.</p>}
    </>
  )
}

// 실시간 채팅(유튜브): 머리줄(주요 채팅/실시간 채팅 · 탑팬 · 더보기), 채팅, 안내 상자, 입력 줄(이모티콘 · 더하기 · 리액션)
function Chat({ live }: { live: Broadcast['live'] }) {
  const settings = local.use()
  const [menu, setMenu] = useState<null | { kind: 'view' | 'more' | 'plus'; anchor: HTMLElement }>(null)
  const open = (kind: 'view' | 'more' | 'plus') => (event: ReactMouseEvent<HTMLButtonElement>) => setMenu({ kind, anchor: event.currentTarget })
  return (
    <section className="bc-chat" aria-labelledby="bc-chat-title">
      <div className="bc-chat-head">
        <h2 id="bc-chat-title" className="sr-only">실시간 채팅</h2>
        <button type="button" className="bc-chat-view" aria-haspopup="dialog" onClick={open('view')}>{settings.chatView === 'top' ? '주요 채팅' : '실시간 채팅'}<Icon name="down" /></button>
        <button type="button" className="bc-topfan" aria-disabled="true" onClick={() => soon('탑팬')}><Icon name="star" />탑팬</button>
        <button type="button" className="bc-icon" aria-label="채팅 더보기" aria-haspopup="dialog" onClick={open('more')}><Icon name="more" /></button>
      </div>
      {live ? <ChatOn key={live.live_id} liveId={live.live_id} onPlus={open('plus')} /> : (
        <>
          <p className="bc-chat-empty">방송을 시작하면 시청자 채팅과 후원이 여기에 나와요.</p>
          <p className="bc-chat-welcome">실시간 채팅이에요. 내가 쓴 채팅은 시청자에게 내 채널 이름으로 보이고, 나쁜 말은 서버가 가려요. 채팅은 방송 중에만 쓸 수 있어요.</p>
          <div className="bc-chat-form">
            <input className="st-input" aria-label="채팅 쓰기" placeholder="채팅..." disabled />
            <button type="button" className="bc-icon bc-send" aria-label="보내기" disabled><Icon name="send" /></button>
          </div>
        </>
      )}
      {menu?.kind === 'view' && (
        <Modal title="채팅 보기 고르기" anchor={menu.anchor} onClose={() => setMenu(null)}>
          {(close) => (
            <div className="menu bc-menu">
              {([['top', '주요 채팅', '스팸일 수 있는 메시지를 빼고 보여 줘요. 지금은 서버가 가린 말만 빠져서 실시간 채팅과 같아요(준비 중).'], ['all', '실시간 채팅', '모든 메시지를 보여 줘요.']] as const).map(([value, label, hint]) => (
                <button key={value} type="button" aria-current={settings.chatView === value || undefined} onClick={() => { setLocal('chatView', value); close() }}>
                  {settings.chatView === value ? <Icon name="check" /> : <span className="bc-menu-gap" />}<span>{label}<small>{hint}</small></span>
                </button>
              ))}
            </div>
          )}
        </Modal>
      )}
      {menu?.kind === 'more' && (
        <Modal title="채팅 더보기" anchor={menu.anchor} onClose={() => setMenu(null)}>
          {(close) => (
            <div className="menu bc-menu">
              <button type="button" aria-disabled="true" onClick={() => soon('커뮤니티 운영')}>커뮤니티 운영<Soon /></button>
              <button type="button" aria-disabled="true" onClick={() => soon('참가자 목록')}>참가자<Soon /></button>
              <button type="button" aria-disabled="true" onClick={() => soon('운영 활동')}>운영 활동<Soon /></button>
              <button type="button" aria-pressed={settings.stamps} onClick={() => setLocal('stamps', !settings.stamps)}>타임스탬프<span className="bc-menu-state">{settings.stamps ? '켜짐' : '꺼짐'}</span></button>
              <button type="button" aria-pressed={settings.reactions} onClick={() => setLocal('reactions', !settings.reactions)}>리액션<span className="bc-menu-state">{settings.reactions ? '켜짐' : '꺼짐'}</span></button>
              <button type="button" aria-disabled="true" onClick={() => soon('채팅 번역')}>채팅 번역<Soon /></button>
              <button type="button" aria-disabled={!live || undefined} onClick={() => { if (!live) return announce('방송 중에만 열 수 있어요.'); close(); window.open(`#/live/${live.live_id}`, '_blank') }}>새 창에서 채팅 열기</button>
              <button type="button" aria-disabled="true" onClick={() => soon('의견 보내기')}>의견 보내기<Soon /></button>
            </div>
          )}
        </Modal>
      )}
      {menu?.kind === 'plus' && (
        <Modal title="시청자와 소통하기" anchor={menu.anchor} onClose={() => setMenu(null)}>
          {(close) => (
            <div className="menu bc-menu">
              <button type="button" aria-disabled="true" onClick={() => soon('설문조사')}>설문조사 시작<Soon /></button>
              <button type="button" onClick={close}>닫기</button>
            </div>
          )}
        </Modal>
      )}
    </section>
  )
}

function ChatOn({ liveId, onPlus }: { liveId: string; onPlus: (event: ReactMouseEvent<HTMLButtonElement>) => void }) {
  const settings = local.use()
  const { chats, link, send } = useChat(liveId, () => {})
  const [text, setText] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [emoji, setEmoji] = useState(false)
  const listRef = useRef<HTMLOListElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  // 새 채팅이 오면 맨 아래로 내린다. 위로 올려 읽는 중이면 그대로 둔다
  const last = chats.at(-1)
  useEffect(() => {
    const list = listRef.current
    if (list && list.scrollHeight - list.scrollTop - list.clientHeight < 120) list.scrollTop = list.scrollHeight
  }, [last])
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim() || busy) return
    setBusy(true)
    try {
      await send(text.trim())
      setText('')
      setNote('')
    } catch (error) {
      const reason = reasonOf(error)
      setNote(reason)
      announce(reason)
    }
    setBusy(false)
  }
  return (
    <>
      {link !== 'on' && <p className="bc-chat-link">{link === 'ended' ? '방송이 끝났어요.' : '채팅 연결이 끊겨 다시 연결하고 있어요.'}</p>}
      <ol ref={listRef} className="bc-chat-list" aria-label={`채팅 ${chats.length}개`} tabIndex={0}>
        {chats.length === 0 && <li className="bc-chat-none">아직 채팅이 없어요.</li>}
        {chats.map((chat, index) => (
          <li key={chat.id ?? `c${index}`} className={chat.amount ? 'bc-gift-line' : undefined}>
            {settings.stamps && chat.at && <time className="bc-stamp">{hhmm(chat.at)}</time>}
            <b>{chat.name}</b>
            {chat.amount && <span className="bc-gift">후원 {chat.amount.toLocaleString('ko-KR')}원</span>}
            <span>{chat.text}</span>
          </li>
        ))}
      </ol>
      <p className="bc-chat-welcome">실시간 채팅이에요. 내가 쓴 채팅은 시청자에게 내 채널 이름으로 보이고, 나쁜 말은 서버가 가려요.</p>
      {emoji && <div className="bc-emoji"><EmojiPicker onPick={(icon) => { setText((old) => old + icon); inputRef.current?.focus() }} onClose={() => { setEmoji(false); inputRef.current?.focus() }} /></div>}
      <form className="bc-chat-form" onSubmit={(event) => void submit(event)}>
        <input ref={inputRef} className="st-input" aria-label="채팅 쓰기" aria-describedby={note ? 'bc-chat-note' : undefined} placeholder="채팅..." value={text} maxLength={200} onChange={(event) => setText(event.target.value)} />
        <button type="button" className="bc-icon" aria-label="이모티콘" aria-expanded={emoji} onClick={() => setEmoji(!emoji)}><Icon name="smile" /></button>
        <button type="button" className="bc-icon" aria-label="시청자와 소통하기" aria-haspopup="dialog" onClick={onPlus}><Icon name="plus" /></button>
        {settings.reactions && <Heart />}
        <button type="submit" className="bc-icon bc-send" aria-label="보내기" aria-disabled={busy || undefined}><Icon name="send" /></button>
      </form>
      {note && <p id="bc-chat-note" className="field-error bc-chat-note">{note}</p>}
    </>
  )
}

// 리액션 하트(유튜브 채팅 입력 줄의 ♥). 시청 화면의 리액션처럼 API가 생기기 전까지 보낸 것은 이 화면에만 떠오른다.
// 시청 화면 것(features/live/Reactions)은 시청 앱 틀(AppLayout) 안에서만 돌아가서 스튜디오에서는 따로 둔다
function Heart() {
  const [rising, setRising] = useState<number[]>([])
  const count = useRef(0)
  function send() {
    const id = count.current++
    setRising((old) => [...old.slice(-10), id])
    setTimeout(() => setRising((old) => old.filter((one) => one !== id)), 1600)
    announce('하트를 보냈어요. 리액션 API가 생기기 전까지 이 화면에만 보여요.')
  }
  return (
    <span className="bc-heart">
      <button type="button" className="bc-icon" aria-label="하트 보내기" onClick={send}><Icon name="heart" /></button>
      {rising.map((id) => <span key={id} className="bc-rise" aria-hidden="true">❤️</span>)}
    </span>
  )
}

const LOCK = <svg className="bc-lock" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 10V7a5 5 0 0 1 10 0v3h1a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h1Zm2 0h6V7a3 3 0 0 0-6 0v3Z" /></svg>

// 스트리밍 소프트웨어 추천(유튜브). 우리가 확인한 무료 프로그램과 넣는 방법
function Software({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="스트리밍 소프트웨어 추천" onClose={onClose}>
      {(close) => (
        <>
          <ul className="bc-software">
            <li><b>OBS Studio</b><span className="bc-here">추천</span><p>무료이고 윈도우·맥·리눅스에서 써요. 이 안내는 OBS를 기준으로 해요.</p></li>
            <li><b>PRISM Live Studio</b><p>무료이고 윈도우·맥에서 써요. [사용자 지정 RTMP]에 같은 값을 넣어요.</p></li>
          </ul>
          <h3 className="bc-software-title">OBS에 넣는 방법</h3>
          <ol className="bc-steps">
            <li>OBS의 [설정] → [방송]에서 서비스를 [사용자 지정]으로 골라요.</li>
            <li>[서버]에 스트림 URL을, [스트림 키]에 스트림 키를 붙여 넣어요.</li>
            <li>[출력]에서 출력 방식을 [고급]으로 바꾸고 키프레임 간격을 2초로 정해요.</li>
            <li>비트레이트는 4,000Kbps 이하로 정해요.</li>
            <li>화면과 소리를 확인하고 [방송 시작]을 눌러요. 누르면 바로 공개돼요.</li>
          </ol>
          <div className="row bc-form-buttons"><button type="button" className="button primary" onClick={close}>확인</button></div>
        </>
      )}
    </Modal>
  )
}

function NewKey({ live, onClose, onNewKey }: { live: boolean; onClose: () => void; onNewKey: () => Promise<string> }) {
  const [busy, setBusy] = useState(false)
  async function renew(close: () => void) {
    if (busy) return
    setBusy(true)
    const problem = await onNewKey()
    setBusy(false)
    close()
    announce(problem || '스트림 키를 새로 만들었어요. OBS에 새 키를 넣어 주세요.')
  }
  return (
    <Modal title="스트림 키를 새로 만들까요?" describedBy="new-key-text" onClose={onClose}>
      {(close) => (
        <>
          <p id="new-key-text">지금 키는 더 쓸 수 없어요.{live && ' 하고 있는 방송도 사이트에서 바로 사라지니, OBS에서도 방송을 멈춰 주세요.'}</p>
          <div className="row">
            <button type="button" className="button" onClick={close}>취소</button>
            <button type="button" className="button primary" aria-disabled={busy || undefined} onClick={() => void renew(close)}>새로 만들기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

// 방송 정보 수정 창(유튜브 「설정 수정」: 세부정보 · 맞춤설정). 제목·설명·카테고리는 서버에 저장하고, 나머지는 이 기기에만 둔다
function Info({ data, onClose, onSave }: { data: Broadcast; onClose: () => void; onSave: (changes: Pick<Broadcast, 'title' | 'description' | 'category'>) => Promise<string> }) {
  const settings = local.use()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [count, setCount] = useState({ title: data.title.length, description: data.description.length })
  const [tags, setTags] = useState(settings.tags)
  async function submit(event: FormEvent<HTMLFormElement>, close: () => void) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    const title = String(form.get('title')).trim()
    if (!title) {
      event.currentTarget.querySelector<HTMLInputElement>('#live-title')!.focus()
      announce('방송 제목을 적어 주세요.')
      return setNote('방송 제목을 적어 주세요.')
    }
    setBusy(true)
    const problem = await onSave({ title, description: String(form.get('description')), category: String(form.get('category')) })
    setBusy(false)
    if (problem) {
      setNote(problem)
      return announce(problem)
    }
    local.set({ ...local.get(), tags, adult: form.get('adult') === 'yes', promo: form.get('promo') === 'yes', who: form.get('who') as Local['who'], slow: form.has('slow') })
    close()
    announce(data.state === 'off' ? '방송 정보를 저장했어요.' : '방송 정보를 저장했어요. 지금 방송에도 바로 적용했어요.')
  }
  return (
    <Modal title="설정 수정" onClose={onClose}>
      {(close) => (
        <form className="bc-form" noValidate onSubmit={(event) => void submit(event, close)} onChange={() => setNote('')}>
          <h3 className="bc-form-section">세부정보</h3>
          <div className="bc-field-row">
            <label htmlFor="live-title">제목(필수 항목)<span className="bc-need" aria-hidden="true">*</span></label>
            <input id="live-title" name="title" className="st-input" defaultValue={data.title} maxLength={100} required placeholder="방송을 설명하는 제목 추가" aria-invalid={note && !count.title ? true : undefined} aria-describedby="live-title-count" onInput={(event) => setCount({ ...count, title: event.currentTarget.value.length })} />
            <p id="live-title-count" className="bc-count">{count.title}/100</p>
          </div>
          <div className="bc-field-row">
            <label htmlFor="live-description">설명</label>
            <textarea id="live-description" name="description" className="st-input" defaultValue={data.description} maxLength={5000} rows={4} placeholder="시청자에게 방송에 대해 자세히 설명" aria-describedby="live-description-count" onInput={(event) => setCount({ ...count, description: event.currentTarget.value.length })} />
            <p id="live-description-count" className="bc-count">{count.description.toLocaleString('ko-KR')}/5,000</p>
          </div>
          <div className="bc-field-row">
            <HashtagInput tags={tags} onChange={setTags} id="live-hashtags" />
            <Here />
          </div>
          <div className="bc-field-row">
            <label htmlFor="live-category">카테고리</label>
            <select id="live-category" name="category" className="st-input" defaultValue={data.category}>{CATEGORIES.map((name) => <option key={name}>{name}</option>)}</select>
          </div>
          <div className="bc-field-row">
            <span className="bc-field-name">썸네일 <Soon /></span>
            <p className="st-hint">1280x720(16:9) JPG·PNG. 올리기 API가 생기면 쓸 수 있어요. 지금은 방송 화면이 5분마다 찍혀 쓰여요.</p>
            <button type="button" className="button st-outline" aria-disabled="true" onClick={() => soon('썸네일 업로드')}>썸네일 업로드</button>
          </div>
          <div className="bc-field-row">
            <span className="bc-field-name">공개 상태</span>
            <p>누구나 (공개) <span className="st-hint">비공개 방송은 아직 지원하지 않아요.</span></p>
          </div>
          <fieldset className="bc-field-row">
            <legend className="bc-field-name">연령 제한 <Here /></legend>
            <label className="bc-radio"><input type="radio" name="adult" value="yes" defaultChecked={settings.adult} /><span>예, 만 19세 이상만 볼 수 있게 할게요</span></label>
            <label className="bc-radio"><input type="radio" name="adult" value="no" defaultChecked={!settings.adult} /><span>아니요, 제한하지 않을게요</span></label>
          </fieldset>
          <fieldset className="bc-field-row">
            <legend className="bc-field-name">유료 프로모션 <Here /></legend>
            <label className="bc-radio"><input type="radio" name="promo" value="yes" defaultChecked={settings.promo} /><span>예, 협찬이나 광고가 들어 있어요</span></label>
            <label className="bc-radio"><input type="radio" name="promo" value="no" defaultChecked={!settings.promo} /><span>아니요, 들어 있지 않아요</span></label>
          </fieldset>
          <h3 className="bc-form-section">맞춤설정</h3>
          <fieldset className="bc-field-row">
            <legend className="bc-field-name">참여자 모드 · 메시지를 보낼 수 있는 사람 <Here /></legend>
            <label className="bc-radio"><input type="radio" name="who" value="all" defaultChecked={settings.who === 'all'} /><span>모든 사용자</span></label>
            <label className="bc-radio"><input type="radio" name="who" value="subscribers" defaultChecked={settings.who === 'subscribers'} /><span>구독자</span></label>
            <label className="bc-radio"><input type="radio" name="who" value="approved" defaultChecked={settings.who === 'approved'} /><span>내가 승인한 사용자</span></label>
          </fieldset>
          <fieldset className="bc-field-row">
            <legend className="bc-field-name">저속 모드 <Here /></legend>
            <label className="bc-radio"><input type="checkbox" name="slow" defaultChecked={settings.slow} /><span>한 사람이 채팅을 너무 자주 보내지 못하게 해요</span></label>
          </fieldset>
          {note && <p className="field-error" role="alert">{note}</p>}
          <div className="row bc-form-buttons">
            <button type="button" className="button" onClick={close}>취소</button>
            <button type="submit" className="button primary" aria-disabled={busy || undefined}>{busy ? '저장하는 중' : '저장'}</button>
          </div>
        </form>
      )}
    </Modal>
  )
}
