import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { speak, stopSpeaking } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import LoginNeeded from '../app/LoginNeeded'
import { failureText, USE_SAMPLE } from '../data/api'
import { byTime, fetchReplay, fetchSaid, isEdited, LONGEST, MOST, saveEdits, withEdits, type Line } from '../data/liveDone'
import { session } from '../data/session'
import type { Video } from '../data/types'
import { attachHls } from '../features/player/attachHls'
import { DESCRIPTION_LINES } from './sample'
import { Page } from './ui'

const EVERY = 10_000 // 다시보기가 만들어졌는지 묻는 간격
const SLOW = 5 * 60_000 // 보통 1~2분 걸린다. 이보다 늦으면 늦다고 알린다
const STATE = { new: '확인 전', ok: '확인함', off: '뺌' }

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${(Math.floor(seconds * 10) % 600 / 10).toFixed(1).padStart(4, '0')}`
const spoken = (seconds: number) => `${Math.floor(seconds / 60)}분 ${Math.round(seconds % 60)}초`
const round = (seconds: number) => Math.round(seconds * 10) / 10

const SAMPLE_LINES: Line[] = DESCRIPTION_LINES.map(({ id, at, text }) => {
  const [minutes, seconds] = at.split(':').map(Number)
  const original = { start: minutes * 60 + seconds, length: round(text.length / 7), text }
  return { id, state: 'new', ...original, original }
})

type Draft = { id: string; text: string; start: number; isNew?: boolean }

// 방송이 끝난 뒤의 화면. 다시보기를 보며 방송에 나간 장면 해설을 확인하고 고친다.
// 방송하기 화면(BroadcastPage)에서 방송이 끝나면 이리로 온다.
export default function LiveDonePage() {
  const { liveId = '' } = useParams()
  const me = session.use()
  if (!USE_SAMPLE && !me?.token) return <LoginNeeded name="방송이 끝났습니다" icon="live" title="로그인하고 방송을 확인하세요" text="로그인하면 끝난 방송의 장면 해설을 확인하고 고칠 수 있습니다." />
  return <Done key={liveId} liveId={liveId} />
}

function Done({ liveId }: { liveId: string }) {
  const titleRef = usePage('방송이 끝났습니다')
  const state = useLocation().state as { title?: string; replay?: boolean } | null // 방송하기에서 왔을 때만 있다
  const kept = state?.replay !== false
  const [video, setVideo] = useState<Video | null>(null)
  const [lines, setLines] = useState<Line[] | null>(USE_SAMPLE ? () => withEdits(liveId, SAMPLE_LINES) : null)
  const [problem, setProblem] = useState('')
  const [slow, setSlow] = useState(false)
  const [turn, setTurn] = useState(0) // [다시 시도]를 누른 횟수

  useEffect(() => {
    if (USE_SAMPLE || !kept) return
    let current = true
    let timer = 0
    const began = Date.now()
    setProblem('')
    async function look() {
      try {
        const replay = await fetchReplay(liveId)
        if (!current) return
        if (!replay) {
          setSlow(Date.now() - began > SLOW)
          timer = window.setTimeout(look, EVERY)
          return
        }
        setVideo(replay)
        const said = replay.playback_url ? await fetchSaid(liveId, replay.playback_url) : []
        if (!current) return
        setLines(withEdits(liveId, said))
        announce(`다시보기가 준비되었습니다. 장면 해설 ${said.length}개를 확인할 수 있습니다.`)
      } catch (error) {
        if (current) setProblem(failureText(error))
      }
    }
    void look()
    return () => { current = false; clearTimeout(timer) }
  }, [liveId, kept, turn])

  const title = video?.title ?? state?.title
  const sub = [title, video && `방송 길이 ${spoken(video.duration_ms / 1000)}`].filter(Boolean).join(' · ')
  return (
    <Page title="방송이 끝났습니다" titleRef={titleRef} real sub={sub || undefined} actions={
      <>
        {video && <Link to={`/watch/${encodeURIComponent(video.video_id)}`} className="button st-outline">다시보기 보기</Link>}
        <Link to="/studio/live" className="button st-outline">방송하기로 돌아가기</Link>
      </>
    }>
      {!kept ? <p className="st-soft-row">다시보기를 남기지 않기로 한 방송입니다. 방송하기의 [방송이 끝나면 다시보기로 남기기]를 켜면 다음 방송부터 해설을 확인할 수 있습니다.</p>
        : problem ? (
          <div className="st-soft-row">
            <p role="alert">{video ? '장면 해설을' : '다시보기를'} 불러오지 못했습니다. {problem}</p>
            <div className="st-row"><button type="button" className="button primary" onClick={() => { setProblem(''); setTurn(turn + 1); titleRef.current?.focus() }}>다시 시도</button></div>
          </div>
        ) : lines ? <Lines liveId={liveId} video={video} first={lines} />
          : <p className="st-soft-row" role="status">{video ? '장면 해설을 불러오고 있습니다.' : slow ? '다시보기가 늦어지고 있습니다. 아주 짧은 방송은 다시보기가 남지 않습니다. 이 화면을 닫고 나중에 다시 와도 됩니다.' : '다시보기를 만들고 있습니다. 보통 1~2분 걸리고, 다 되면 이 화면에 나옵니다.'}</p>}
    </Page>
  )
}

function Lines({ liveId, video, first }: { liveId: string; video: Video | null; first: Line[] }) {
  const [lines, setLines] = useState(first)
  const [selected, setSelected] = useState<string | undefined>((first.find((line) => line.state === 'new') ?? first[0])?.id)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [note, setNote] = useState('')
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState<string | null>(null) // 들어 보고 있는 줄
  const player = useRef<HTMLVideoElement>(null)
  const trial = useRef<{ line: Line; said: boolean } | null>(null)
  const volume = useRef(1)
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({})
  const addRef = useRef<HTMLButtonElement>(null)

  const url = video?.playback_url ?? null
  useEffect(() => {
    const element = player.current
    if (!element || !url) return
    const stop = new AbortController()
    const failed = () => { if (!stop.signal.aborted) setNote('영상을 재생하지 못했습니다. 새로 고쳐 주세요.') }
    Promise.resolve(attachHls(element, url)(stop.signal, failed, () => {})).catch(failed)
    return () => stop.abort()
  }, [url])

  const end = Math.max(video ? video.duration_ms / 1000 : 0, ...lines.map((line) => line.start + line.length), 1)
  const pace = first.reduce((sum, line) => sum + (line.original?.text.length ?? 0), 0) / first.reduce((sum, line) => sum + (line.original?.length ?? 0), 0) || 7 // 1초에 읽는 글자 수
  const lengthOf = (text: string, original?: Line['original']) => text === original?.text ? original.length : round(Math.max(0.5, text.length / pace))
  const left = lines.filter((line) => line.state === 'new').length
  const off = lines.filter((line) => line.state === 'off').length
  const focus = (id?: string) => setTimeout(() => (id ? buttons.current[id] : addRef.current)?.focus())

  function save(next: Line[], said: string) {
    const sorted = byTime(next)
    setLines(sorted)
    const saved = saveEdits(liveId, sorted)
    setNote(saved ? '' : '이 브라우저에 저장하지 못했습니다. 화면을 닫으면 고친 것이 사라집니다.')
    announce(saved ? said : `${said} 이 브라우저에 저장하지 못했습니다.`)
  }
  const change = (line: Line, to: Partial<Line>, said: string) => save(lines.map((old) => (old.id === line.id ? { ...old, ...to } : old)), said)

  function choose(line: Line) {
    endTrial()
    setSelected(line.id)
    setTime(line.start)
    if (player.current) player.current.currentTime = line.start
  }
  function confirm(line: Line) {
    change(line, { state: 'ok', bad: false }, `${clock(line.start)} 해설을 확인했습니다.`)
    const waiting = lines.filter((other) => other.state === 'new' && other.id !== line.id)
    const next = waiting.find((other) => other.start >= line.start) ?? waiting[0]
    if (next) choose(next)
    focus((next ?? line).id)
  }
  function remove(line: Line) {
    endTrial()
    if (line.original) return change(line, { state: 'off' }, `${clock(line.start)} 해설을 뺐습니다.`)
    save(lines.filter((old) => old !== line), '더한 해설을 지웠습니다.')
    focus()
  }

  // ---- 고치기 ----
  function edit(line: Line) { choose(line); setDraft({ id: line.id, text: line.text, start: line.start }) }
  function add() {
    endTrial()
    player.current?.pause()
    setDraft({ id: `new-${Date.now()}`, text: '', start: round(player.current?.currentTime ?? time), isNew: true })
  }
  function stopEdit() {
    const id = draft?.isNew ? undefined : draft?.id
    endTrial()
    setDraft(null)
    focus(id)
  }
  const drafted = draft && (() => {
    const old = lines.find((line) => line.id === draft.id)
    const text = draft.text.trim()
    return { id: draft.id, original: old?.original, text, start: draft.start, length: lengthOf(text, old?.original), state: 'ok' as const, bad: false }
  })()
  const clash = drafted && lines.find((line) => line.id !== drafted.id && line.state !== 'off' && drafted.start < line.start + line.length && line.start < drafted.start + drafted.length)
  const move = (step: number) => setDraft((old) => {
    if (!old) return old
    const start = round(Math.min(Math.max(old.start + step, 0), end - 0.5))
    announce(`시작 ${clock(start)}`)
    return { ...old, start }
  })
  function finish() {
    if (!drafted) return
    if (!drafted.text) { document.getElementById('line-text')?.focus(); return announce('해설을 적어 주세요.') }
    if (clash) return announce(`${clock(clash.start)} 해설과 겹칩니다. 문장을 줄이거나 시작 시각을 옮겨 주세요.`)
    endTrial()
    save([...lines.filter((line) => line.id !== drafted.id), drafted], `${clock(drafted.start)} 해설을 저장하고 확인했습니다.`)
    setSelected(drafted.id)
    setDraft(null)
    focus(drafted.id)
  }

  // ---- 들어 보기: 다시보기의 소리를 줄이고 그 자리에서 해설을 읽는다 ----
  const endTrial = useCallback(() => {
    if (!trial.current) return
    trial.current = null
    setPlaying(null)
    stopSpeaking()
    if (player.current) { player.current.volume = volume.current; player.current.pause() }
  }, [])
  function listen(line: Line) {
    if (trial.current?.line.id === line.id) return endTrial()
    endTrial()
    if (!line.text) return announce('해설을 적어 주세요.')
    trial.current = { line, said: false }
    setPlaying(line.id)
    if (!draft) setSelected(line.id)
    const element = player.current
    if (!element) return say()
    volume.current = element.volume
    element.currentTime = Math.max(0, line.start - 1.5)
    element.play().catch(() => { if (trial.current?.line === line) { endTrial(); setNote('영상을 재생하지 못했습니다.') } })
  }
  function say() {
    const now = trial.current
    if (!now || now.said) return
    now.said = true
    if (player.current) player.current.volume = volume.current * 0.3
    speak(now.line.text, () => { if (trial.current === now) endTrial() }, now.line.id)
  }
  function tick(element: HTMLVideoElement) {
    setTime(element.currentTime)
    if (trial.current && !element.seeking && element.currentTime >= trial.current.line.start) say()
  }

  const form = draft && drafted && (
    <div className="st-review-edit">
      <label htmlFor="line-text">장면 해설</label>
      <textarea id="line-text" className="st-text st-area" rows={2} maxLength={LONGEST} autoFocus aria-describedby="line-fit" value={draft.text} onChange={(event) => setDraft({ ...draft, text: event.target.value })} />
      <div className="st-row" role="group" aria-label="시작 시각">
        <span>시작 <b>{clock(draft.start)}</b></span>
        <button type="button" className="button st-outline" onClick={() => move(-0.5)}>0.5초 앞으로</button>
        <button type="button" className="button st-outline" onClick={() => move(0.5)}>0.5초 뒤로</button>
      </div>
      <p id="line-fit" className={clash ? 'field-error' : 'st-hint'}>{drafted.text ? `읽는 데 약 ${drafted.length.toFixed(1)}초 걸립니다.` : '보지 않고도 알 수 있게 장면을 짧게 적어 주세요.'}{clash && ` ${clock(clash.start)} 해설과 겹칩니다. 줄이거나 옮겨 주세요.`}</p>
      <div className="st-review-buttons">
        <button type="button" className="button st-soft" onClick={() => listen(drafted)}>{playing === draft.id ? '그만 듣기' : '들어 보기'}</button>
        <button type="button" className="button st-soft" onClick={stopEdit}>취소</button>
        <button type="button" className="button primary" onClick={finish}>저장하고 확인</button>
      </div>
    </div>
  )

  return (
    <>
      <p className="st-example"><b>안내</b>{USE_SAMPLE ? '예시 해설입니다. ' : ''}고친 해설은 지금 이 브라우저에만 저장됩니다. 다시보기에 해설을 넣는 기능은 준비 중입니다.</p>
      <div className="st-review">
        <section className="st-review-left st-done-video" aria-labelledby="done-video">
          <h2 id="done-video">다시보기</h2>
          {url ? <video ref={player} controls playsInline poster={video?.thumbnail_url ?? undefined} aria-label="다시보기 영상" onTimeUpdate={(event) => tick(event.currentTarget)} />
            : <div className="st-review-screen"><span className="st-hint st-review-time-now">예시에는 영상이 없습니다 · {clock(time)}</span></div>}
          <div className="st-tracks" aria-hidden="true">
            <div className="st-track">
              <span>장면 해설</span>
              <div className="st-track-line description">
                {lines.map((line) => <i key={line.id} className={`${line.state}${line.id === selected ? ' now' : ''}`} style={{ left: `${(line.start / end) * 100}%`, width: `${Math.max(0.6, (line.length / end) * 100)}%` }} />)}
                <b className="st-playhead" style={{ left: `${Math.min(100, (time / end) * 100)}%` }} />
              </div>
            </div>
          </div>
          <p className="st-hint">[들어 보기]는 이 기기의 음성으로 읽습니다. 방송에 나간 목소리와 다를 수 있습니다.</p>
        </section>

        <section className="st-review-right" aria-labelledby="done-lines">
          <div className="st-box-head">
            <h2 id="done-lines">{lines.length === 0 ? '방송에 나간 장면 해설이 없습니다' : left ? `확인할 장면 해설 ${left}개` : '장면 해설을 모두 확인했습니다'}{off > 0 && <span className="st-box-tag">뺀 해설 {off}개</span>}</h2>
            <button ref={addRef} type="button" className="button st-outline" aria-disabled={!!draft || undefined} onClick={() => { if (!draft) add() }}>지금 위치에 해설 추가</button>
          </div>
          {note && <p className="field-error" role="alert">{note}</p>}
          {first.filter((line) => line.original).length >= MOST && <p className="st-hint">방송에 나간 해설 가운데 마지막 {MOST}개만 볼 수 있습니다.</p>}
          {draft?.isNew && <div className="st-review-card now">{form}</div>}
          <ul className="st-review-list" role="list">
            {lines.map((line) => {
              const name = <span className="sr-only">: {clock(line.start)} 해설</span>
              return (
                <li key={line.id} className={selected === line.id ? 'st-review-card now' : 'st-review-card'}>
                  <p className="st-review-meta">
                    <button type="button" className="st-review-time" aria-pressed={selected === line.id} onClick={() => choose(line)}>{clock(line.start)}<span className="sr-only"> 영상에서 보기</span></button>
                    <span className={line.state === 'new' ? 'st-unsure' : 'st-done'}>{STATE[line.state]}</span>
                    {line.original ? isEdited(line) && <span className="st-done">고침</span> : <span className="st-done">직접 더함</span>}
                  </p>
                  {draft?.id === line.id ? form : (
                    <div className="st-review-body">
                      <p>{line.state === 'off' ? <del>{line.text}</del> : line.text}</p>
                      <div className="st-review-buttons">
                        <button type="button" className="button st-soft" onClick={() => listen(line)}>{playing === line.id ? '그만 듣기' : '들어 보기'}{name}</button>
                        {line.state === 'off'
                          ? <button type="button" className="button st-outline" onClick={() => change(line, { state: 'new', bad: false }, `${clock(line.start)} 해설을 다시 넣었습니다.`)}>다시 넣기{name}</button>
                          : <button type="button" className="button st-soft" onClick={() => remove(line)}>빼기{name}</button>}
                        {line.state !== 'off' && <button ref={(node) => { buttons.current[line.id] = node }} type="button" className={line.state === 'ok' ? 'button st-outline' : 'button st-soft'} onClick={() => edit(line)}>고치기{name}</button>}
                        {line.state === 'new' && <button type="button" className="button primary" onClick={() => confirm(line)}>확인{name}</button>}
                      </div>
                      {line.state === 'off' && <label className="check"><input type="checkbox" checked={!!line.bad} onChange={(event) => change(line, { bad: event.target.checked }, event.target.checked ? '화면이나 소리가 잘못된 장면으로 표시했습니다.' : '표시를 지웠습니다.')} /><span>화면이나 소리가 잘못된 장면</span></label>}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </section>
      </div>
    </>
  )
}
