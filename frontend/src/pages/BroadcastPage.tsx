import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { usePage } from '../a11y/usePage'
import LoginNeeded from '../app/LoginNeeded'
import { ApiError, failureText } from '../data/api'
import { CATEGORIES, changeBroadcast, fetchBroadcast, makeNewKey, saveFailure, type Broadcast } from '../data/broadcast'
import { session } from '../data/session'
import { onFailure } from '../data/ViewerProvider'
import DetectionEditor from '../features/broadcast/DetectionEditor'
import { Box, Page } from '../studio/ui'
import { Loading, Message } from './WatchPage'

const EVERY = 5000 // 방송이 시작됐는지 묻는 간격(docs/interfaces/live-studio.md)
const STATES = {
  off: { name: '방송 전', text: '아래 세 가지를 준비한 뒤 OBS에서 [방송 시작]을 누르세요. 누르면 바로 공개됩니다.' },
  preparing: { name: '준비 중', text: '송출을 받았습니다. 약 30초 뒤에 시청자에게 보입니다.' },
  on: { name: '방송 중', text: '시청자에게 보이고 있습니다. 끝내려면 OBS에서 [방송 중단]을 누르세요.' },
}

// 스트리머가 방송을 준비하는 화면. 스튜디오 틀 안에 나온다(studio/LivePrepPage.tsx). 방송은 OBS에서 시작하고 끝낸다(#170).
export default function BroadcastPage() {
  const token = session.use()?.token
  if (!token) return <LoginNeeded name="방송하기" icon="live" title="로그인하고 방송을 시작하세요" text="로그인하면 OBS에 넣을 송출 키를 받을 수 있습니다." />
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
  if (failed) return <Message title="방송 설정을 불러오지 못했습니다" text={failed} onRetry={load} />
  if (!data) return <Loading title="방송 설정을 불러오고 있습니다" />
  return <Studio token={token} data={data} onData={setData} />
}

function Forbidden() {
  const titleRef = usePage('방송하기')
  return (
    <div className="login-needed">
      <h1 ref={titleRef} tabIndex={-1}>체험 계정으로는 방송할 수 없습니다</h1>
      <p>내 계정을 만들거나 다른 계정으로 로그인해 주세요.</p>
      <Link to="/signup" className="button outline">회원가입</Link>
    </div>
  )
}

function Studio({ token, data, onData }: { token: string; data: Broadcast; onData: (change: (old: Broadcast | null) => Broadcast | null) => void }) {
  const titleRef = usePage('방송하기')
  const { state, live } = data
  const { name, text } = STATES[state]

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
  // 방송이 끝나면 해설을 확인하는 화면으로 간다. 글을 쓰던 중이면 잃지 않게 옮기지 않고 버튼만 보인다.
  const navigate = useNavigate()
  const last = useRef<string | null>(null) // 시청자에게 보이던 방송의 번호
  const [ended, setEnded] = useState<string | null>(null)
  const done = { title: data.title, replay: data.save_replay }
  useEffect(() => {
    if (state === 'on') { last.current = live?.live_id ?? null; setEnded(null) }
    if (state !== 'off' || !last.current) return
    const path = `/studio/live/done/${last.current}`
    last.current = null
    if (document.activeElement?.matches('input, textarea, select')) setEnded(path)
    else navigate(path, { state: done })
  }, [state, live])
  const [told, setTold] = useState(state)
  useEffect(() => {
    if (state === told) return
    setTold(state)
    announce(`${STATES[state].name}. ${state === 'off' ? '방송이 끝났습니다.' : STATES[state].text}`)
  }, [state, told])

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

  return (
    <Page title="방송하기" titleRef={titleRef} real>
      <div className="broadcast">
        <div className={`broadcast-state ${state}`}>
          <p><b>{name}</b>{live && state === 'on' && ` · 시청자 ${live.viewer_count.toLocaleString()}명`}</p>
          <p>{text}</p>
          {ended && <Link to={ended} state={done} className="button primary">끝난 방송의 해설 확인하기</Link>}
          {live && state === 'on' && <Link to={`/live/${live.live_id}`} target="_blank" className="button st-outline">시청 화면 새 창으로 열기</Link>}
        </div>
        <div className="st-live">
          <Connection data={data} onNewKey={() => change(() => makeNewKey(token), ['stream_key', 'state', 'live'])} />
          <Info data={data} onSave={(info) => change(() => changeBroadcast(token, info), ['title', 'description', 'category', 'save_replay', 'live'])} />
        </div>
        <Box title="3. 탐지 영역" sub="AI가 장면 해설을 만들 때 특히 살필 자리를 방송 전에 정해 둡니다. 저장하면 다음 방송에도 그대로 쓰고, 방송 중에도 고칠 수 있습니다. 정하지 않아도 해설은 만들어집니다.">
          <DetectionEditor saved={data.detection} liveUrl={state === 'on' ? live?.playback_url ?? null : null} onSave={(detection) => change(() => changeBroadcast(token, { detection }), ['detection'])} />
        </Box>
      </div>
    </Page>
  )
}

function Connection({ data, onNewKey }: { data: Broadcast; onNewKey: () => Promise<string> }) {
  const [asking, setAsking] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const tell = (text: string) => { setNote(text); announce(text) }
  async function copy(text: string, name: string) {
    try {
      await navigator.clipboard.writeText(text)
      tell(`${name} 복사했습니다.`)
    } catch {
      tell('복사하지 못했습니다. 브라우저에서 복사를 허용해 주세요.')
    }
  }
  async function renew(close: () => void) {
    if (busy) return
    setBusy(true)
    const problem = await onNewKey()
    setBusy(false)
    close()
    tell(problem || '송출 키를 새로 만들었습니다. OBS에 새 키를 넣어 주세요.')
  }
  return (
    <Box title="1. OBS 연결">
      <dl className="broadcast-keys">
        <div><dt>서버</dt><dd>{data.server_url}</dd><button type="button" className="button st-outline" onClick={() => void copy(data.server_url, '서버 주소를')}>서버 주소 복사</button></div>
        <div><dt>스트림 키</dt><dd>보이지 않게 숨겼습니다</dd><button type="button" className="button st-outline" onClick={() => void copy(data.stream_key, '스트림 키를')}>스트림 키 복사</button></div>
      </dl>
      <p className="hint">스트림 키를 아는 사람은 내 채널로 방송할 수 있습니다. 다른 사람에게 보여 주지 마세요.</p>
      <div className="row"><button type="button" className="button st-outline" onClick={() => setAsking(true)}>스트림 키 새로 만들기</button><span className="hint">{note}</span></div>
      <details>
        <summary>OBS 설정 방법</summary>
        <ol>
          <li>OBS의 [설정] → [방송]에서 서비스를 [사용자 지정]으로 고릅니다.</li>
          <li>[서버]와 [스트림 키]에 위에서 복사한 것을 붙여 넣습니다.</li>
          <li>[출력]에서 출력 방식을 [고급]으로 바꾸고 키프레임 간격을 2초로 정합니다.</li>
          <li>비트레이트는 4,000Kbps 이하로 정합니다.</li>
          <li>화면과 소리를 확인하고 [방송 시작]을 누릅니다. 누르면 바로 공개됩니다.</li>
        </ol>
      </details>
      {asking && (
        <Modal title="스트림 키를 새로 만들까요?" describedBy="new-key-text" onClose={() => setAsking(false)}>
          {(close) => (
            <>
              <p id="new-key-text">지금 키는 더 쓸 수 없습니다.{data.state !== 'off' && ' 하고 있는 방송도 사이트에서 바로 사라지니, OBS에서도 방송을 멈춰 주세요.'}</p>
              <div className="row">
                <button type="button" className="button" onClick={close}>취소</button>
                <button type="button" className="button primary" aria-disabled={busy || undefined} onClick={() => void renew(close)}>새로 만들기</button>
              </div>
            </>
          )}
        </Modal>
      )}
    </Box>
  )
}

function Info({ data, onSave }: { data: Broadcast; onSave: (changes: Pick<Broadcast, 'title' | 'description' | 'category' | 'save_replay'>) => Promise<string> }) {
  const [note, setNote] = useState<{ text: string; bad?: boolean }>({ text: '' })
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    const title = String(form.get('title')).trim()
    if (!title) {
      event.currentTarget.querySelector<HTMLInputElement>('#live-title')!.focus()
      announce('방송 제목을 적어 주세요.')
      return setNote({ text: '방송 제목을 적어 주세요.', bad: true })
    }
    setBusy(true)
    const problem = await onSave({ title, description: String(form.get('description')), category: String(form.get('category')), save_replay: form.has('save_replay') })
    setBusy(false)
    const text = problem || (data.state === 'off' ? '저장했습니다.' : '저장했습니다. 지금 방송에도 바로 적용했습니다.')
    setNote({ text, bad: !!problem })
    announce(text)
  }
  return (
    <Box title="2. 방송 정보">
      <form noValidate onSubmit={(event) => void submit(event)} onChange={() => setNote({ text: '' })}>
        <div className="field"><label htmlFor="live-title">제목</label><input id="live-title" name="title" defaultValue={data.title} maxLength={100} required /></div>
        <div className="field"><label htmlFor="live-description">설명</label><textarea id="live-description" name="description" defaultValue={data.description} maxLength={5000} rows={3} /></div>
        <div className="field"><label htmlFor="live-category">분류</label><select id="live-category" name="category" defaultValue={data.category}>{CATEGORIES.map((name) => <option key={name}>{name}</option>)}</select></div>
        <label className="check"><input type="checkbox" name="save_replay" defaultChecked={data.save_replay} /><span>방송이 끝나면 다시보기로 남기기</span></label>
        <div className="row broadcast-save"><button type="submit" className="button primary" aria-disabled={busy || undefined}>{busy ? '저장하는 중' : '방송 정보 저장'}</button><span className={note.bad ? 'field-error' : 'hint'}>{note.text}</span></div>
      </form>
    </Box>
  )
}
