import { useCallback, useEffect, useLayoutEffect, useRef, useState, type PointerEvent, type ReactNode } from 'react'
import { useLocation, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { speak, stopSpeaking } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import LoginNeeded from '../app/LoginNeeded'
import { failureText, USE_SAMPLE } from '../data/api'
import { byTime, fetchReplay, fetchSaid, isEdited, liveIdOf, LONGEST, MOST, saveEdits, withEdits, type Line } from '../data/narration'
import { session } from '../data/session'
import type { Video } from '../data/types'
import { onFailure } from '../data/ViewerProvider'
import { attachHls } from '../features/player/attachHls'
import { DESCRIPTION_LINES } from './sample'
import { useVideoMenu } from './StudioLayout'
import { Page } from './ui'

const EVERY = 10_000 // 다시보기가 만들어졌는지 묻는 간격
const SLOW = 5 * 60_000 // 보통 1~2분 걸린다. 이보다 늦으면 늦다고 알린다
const STATE = { new: '확인 전', ok: '확인함', off: '뺌' }

const clock = (seconds: number) => {
  const tenths = Math.floor(seconds * 10 + 0.001) // 32.3 * 10이 322.999…가 되는 것을 막는다
  return `${Math.floor(tenths / 600)}:${(tenths % 600 / 10).toFixed(1).padStart(4, '0')}`
}
// 적은 시각을 초로 바꾼다. 90, 1:30, 1:30.5, 1:02:03을 받고, 알 수 없으면 null
const secondsOf = (text: string) => {
  const parts = text.trim().split(':')
  if (parts.length > 3 || !parts.every((part, i) => (i === parts.length - 1 ? /^\d+(\.\d+)?$/ : /^\d+$/).test(part) && (i === 0 || Number(part) < 60))) return null
  return round(parts.reduce((sum, part) => sum * 60 + Number(part), 0))
}
const spoken = (seconds: number) => `${Math.floor(seconds / 60)}분 ${Math.round(seconds % 60)}초`
const round = (seconds: number) => Math.round(seconds * 10) / 10

const SAMPLE_LINES: Line[] = DESCRIPTION_LINES.map(({ id, at, text }) => {
  const [minutes, seconds] = at.split(':').map(Number)
  const original = { start: minutes * 60 + seconds, length: round(text.length / 7), text }
  return { id, state: 'new', ...original, original }
})

type Draft = { id: string; text: string; start: number; at: string; isNew?: boolean }

// 동영상 편집기. 왼쪽에 영상, 오른쪽에 나레이션 목록, 아래에 타임라인이 있다.
// 지금은 끝난 방송의 다시보기에서 나레이션만 고친다. 방송이 끝나면 뜨는 창(StreamDoneDialog)에서 온다.
export default function VideoEditorPage() {
  const { videoId = '' } = useParams()
  const me = session.use()
  if (!USE_SAMPLE && !me?.token) return <LoginNeeded name="동영상 편집기" icon="live" title="로그인하고 영상을 수정하세요" text="로그인하면 끝난 방송의 나레이션을 확인하고 고칠 수 있습니다." />
  return <Editor key={videoId} videoId={videoId} />
}

function Editor({ videoId }: { videoId: string }) {
  const titleRef = usePage('동영상 편집기')
  const liveId = liveIdOf(videoId)
  const state = useLocation().state as { title?: string } | null // 방송하기에서 왔을 때만 있다
  const [video, setVideo] = useState<Video | null>(null)
  const [lines, setLines] = useState<Line[] | null>(USE_SAMPLE ? () => withEdits(liveId, SAMPLE_LINES) : null)
  const [problem, setProblem] = useState('')
  const [slow, setSlow] = useState(false)
  const [turn, setTurn] = useState(0) // [다시 시도]를 누른 횟수

  useEffect(() => {
    if (USE_SAMPLE) return
    let current = true
    let timer = 0
    const began = Date.now()
    setProblem('')
    async function look() {
      try {
        const replay = await fetchReplay(videoId)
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
        announce(`다시보기가 준비되었습니다. 나레이션 ${said.length}개를 확인할 수 있습니다.`)
      } catch (error) {
        if (!current) return
        onFailure(error)
        setProblem(failureText(error))
      }
    }
    void look()
    return () => { current = false; clearTimeout(timer) }
  }, [videoId, liveId, turn])

  const title = video?.title ?? state?.title
  useVideoMenu(title, video)
  const sub = [title, video && `영상 길이 ${spoken(video.duration_ms / 1000)}`].filter(Boolean).join(' · ')
  return (
    <Page title="동영상 편집기" titleRef={titleRef} real sub={sub || undefined}>
      {problem ? (
          <div className="st-soft-row">
            <p role="alert">{video ? '나레이션을' : '다시보기를'} 불러오지 못했습니다. {problem}</p>
            <div className="st-row"><button type="button" className="button primary" onClick={() => { setProblem(''); setTurn(turn + 1); titleRef.current?.focus() }}>다시 시도</button></div>
          </div>
        ) : lines ? <Workspace liveId={liveId} video={video} first={lines} />
          : <p className="st-soft-row" role="status">{video ? '나레이션을 불러오고 있습니다.' : slow ? '처리가 늦어지고 있습니다. 아주 짧은 방송이나 다시보기를 남기지 않은 방송은 수정할 수 없습니다.' : !state ? '영상을 찾지 못했습니다. 방금 끝난 방송이면 1~2분 뒤에 저절로 열립니다.' : '라이브 스트림을 처리하고 있습니다. 보통 1~2분 걸리고, 다 되면 여기에서 수정할 수 있습니다.'}</p>}
    </Page>
  )
}

function Workspace({ liveId, video, first }: { liveId: string; video: Video | null; first: Line[] }) {
  const [lines, setLines] = useState(first)
  const [past, setPast] = useState<Line[][]>([]) // 실행취소로 돌아갈 상태
  const [future, setFuture] = useState<Line[][]>([])
  const [selected, setSelected] = useState<string | undefined>((first.find((line) => line.state === 'new') ?? first[0])?.id)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [note, setNote] = useState('') // 방금 한 일이 안 된 까닭. 다른 일을 하면 지운다
  const [unsaved, setUnsaved] = useState(false)
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState<string | null>(null) // 들어 보고 있는 줄
  const player = useRef<HTMLVideoElement>(null)
  const trial = useRef<{ line: Line; said: boolean; timer: number } | null>(null)
  const volume = useRef(1)
  const rows = useRef<Record<string, HTMLButtonElement | null>>({})
  const addRef = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const tell = (text: string) => { setNote(text); announce(text) }

  // 고른 줄이 목록에서 가려져 있으면 목록만 움직여 보여 준다
  useEffect(() => {
    const box = list.current?.getBoundingClientRect()
    const card = list.current?.querySelector('.now')?.getBoundingClientRect()
    if (!box || !card) return
    if (card.top < box.top) list.current!.scrollTop += card.top - box.top
    else if (card.bottom > box.bottom) list.current!.scrollTop += Math.min(card.bottom - box.bottom, card.top - box.top)
  }, [selected, draft?.id])

  const url = video?.playback_url ?? null
  useEffect(() => {
    const element = player.current
    if (!element || !url) return
    const stop = new AbortController()
    const failed = () => { if (!stop.signal.aborted) setNote('영상을 재생하지 못했습니다. 새로 고쳐 주세요.') }
    Promise.resolve(attachHls(element, url)(stop.signal, failed, () => {})).catch(failed)
    return () => stop.abort()
  }, [url])

  const ends = (line: Pick<Line, 'start' | 'length'>) => round(line.start + line.length)
  const limit = video?.duration_ms ? video.duration_ms / 1000 : Math.max(0, ...first.map(ends)) + 10 // 영상의 끝. 나레이션은 이 안에 둔다
  const end = Math.max(limit, ...lines.map(ends)) // 타임라인의 끝
  const pace = first.reduce((sum, line) => sum + (line.original?.text.length ?? 0), 0) / first.reduce((sum, line) => sum + (line.original?.length ?? 0), 0) || 7 // 1초에 읽는 글자 수
  const lengthOf = (text: string, original?: Line['original']) => text === original?.text ? original.length : round(Math.max(0.5, text.length / pace))
  const left = lines.filter((line) => line.state === 'new').length
  const off = lines.filter((line) => line.state === 'off').length
  const focus = (id?: string) => setTimeout(() => ((id && rows.current[id]) || addRef.current)?.focus())
  const clashOf = (mine: Line) => lines.find((line) => line.id !== mine.id && line.state !== 'off' && mine.start < ends(line) && line.start < ends(mine))

  // ---- 바꾸고 저장하기 ----
  function put(next: Line[], said: string) {
    const sorted = byTime(next)
    setLines(sorted)
    setNote('')
    // 고른 줄이 없어졌으면 그 자리에서 가까운 줄을 고른다
    if (!sorted.some((line) => line.id === selected)) {
      const from = lines.find((line) => line.id === selected)?.start ?? 0
      setSelected([...sorted].sort((a, b) => Math.abs(a.start - from) - Math.abs(b.start - from))[0]?.id)
    }
    setUnsaved(!saveEdits(liveId, sorted)) // 저장하지 못하면 role="alert"인 글이 알린다
    announce(said)
  }
  function save(next: Line[], said: string) {
    setPast([...past, lines])
    setFuture([])
    put(next, said)
  }
  const change = (line: Line, to: Partial<Line>, said: string) => save(lines.map((old) => (old.id === line.id ? { ...old, ...to } : old)), said)
  function undo() {
    if (!past.length) return announce('되돌릴 것이 없습니다.')
    if (!free()) return
    endTrial()
    setPast(past.slice(0, -1))
    setFuture([lines, ...future])
    put(past.at(-1)!, '실행을 취소했습니다.')
  }
  function redo() {
    if (!future.length) return announce('다시 실행할 것이 없습니다.')
    if (!free()) return
    endTrial()
    setPast([...past, lines])
    setFuture(future.slice(1))
    put(future[0], '다시 실행했습니다.')
  }

  // 쓰던 글을 잃지 않게, 고치던 것이 있으면 막고 알린다. 바꾼 것이 없으면 그냥 닫는다
  function free() {
    if (!draft) return true
    const old = lines.find((line) => line.id === draft.id)
    if (draft.text.trim() === (old?.text ?? '') && (!old || secondsOf(draft.at) === old.start)) { setDraft(null); return true }
    tell('고치던 나레이션을 먼저 저장하거나 취소해 주세요.')
    setTimeout(() => document.getElementById('line-text')?.focus())
    return false
  }
  function seek(to: number) {
    endTrial()
    setNote('')
    setTime(to)
    if (player.current) player.current.currentTime = to
  }
  function choose(line: Line) {
    if (!free()) return
    seek(line.start)
    setSelected(line.id)
  }
  function confirm(line: Line) {
    change(line, { state: 'ok' }, `${clock(line.start)} 나레이션을 확인했습니다.`)
    const waiting = lines.filter((other) => other.state === 'new' && other.id !== line.id)
    const next = waiting.find((other) => other.start >= line.start) ?? waiting[0]
    if (next) choose(next)
    focus((next ?? line).id)
  }
  function remove(line: Line) {
    endTrial()
    if (line.original) change(line, { state: 'off' }, `${clock(line.start)} 나레이션을 뺐습니다.`)
    else save(lines.filter((old) => old !== line), '더한 나레이션을 지웠습니다.')
    focus(line.original ? line.id : undefined)
  }
  function restore(line: Line) {
    const over = clashOf(line)
    if (over) return tell(`${clock(over.start)} 나레이션과 겹쳐서 다시 넣지 못했습니다. 그 나레이션을 먼저 옮기거나 빼 주세요.`)
    change(line, { state: 'new' }, `${clock(line.start)} 나레이션을 다시 넣었습니다.`)
    focus(line.id)
  }
  // 타임라인에서 끌어 옮긴 것. 목록의 [고치기]에서도 시작 시각을 바꿀 수 있다
  function place(line: Line, start: number) {
    endTrial()
    setSelected(line.id)
    const over = clashOf({ ...line, start })
    if (over) return tell(`${clock(over.start)} 나레이션과 겹쳐서 옮기지 않았습니다.`)
    change(line, { start }, `나레이션을 ${clock(start)}로 옮겼습니다.`)
  }

  // ---- 고치기 ----
  function edit(line: Line) {
    if (!free()) return
    choose(line)
    setDraft({ id: line.id, text: line.text, start: line.start, at: clock(line.start) })
  }
  const latest = Math.max(0, round(limit - 0.5)) // 가장 늦게 시작할 수 있는 시각
  const here = () => Math.min(latest, round(player.current?.currentTime ?? time)) // 영상이 지금 있는 위치
  function add() {
    if (!free()) return
    endTrial()
    setNote('')
    player.current?.pause()
    const start = here()
    setDraft({ id: `new-${Date.now()}`, text: '', start, at: clock(start), isNew: true })
  }
  function stopEdit() {
    const id = draft?.isNew ? undefined : draft?.id
    endTrial()
    setNote('')
    setDraft(null)
    focus(id)
  }
  const made = (from: Draft) => {
    const old = lines.find((line) => line.id === from.id)
    const text = from.text.trim()
    return { id: from.id, original: old?.original, text, start: from.start, length: lengthOf(text, old?.original), state: 'ok' as const }
  }
  // 저장할 수 없는 까닭. 없으면 빈 글
  const wrongOf = (line: Line) => {
    const over = clashOf(line)
    if (over) return `${clock(over.start)} 나레이션과 겹칩니다. 글을 줄이거나 시각을 옮겨 주세요.`
    return ends(line) > limit + 0.5 ? '영상이 끝난 뒤까지 이어집니다. 글을 줄이거나 시각을 옮겨 주세요.' : ''
  }
  const drafted = draft && made(draft)
  const wrong = drafted ? badTime(draft) || wrongOf(drafted) : ''
  // 시작 시각을 잘못 적은 까닭. 없으면 빈 글
  function badTime({ at }: Draft) {
    const start = secondsOf(at)
    if (start === null) return '시작 시각을 30:00처럼 적어 주세요.'
    return start > latest ? `영상이 ${clock(limit)}에 끝납니다. 시작 시각을 ${clock(latest)}까지 적을 수 있습니다.` : ''
  }
  function write(next: Draft, said = '') {
    setDraft(next)
    const now = badTime(next) || wrongOf(made(next))
    const fit = now === wrong ? '' : now || '이제 저장할 수 있습니다.' // 겹치기 시작하거나 풀릴 때만 알린다
    if (said || fit) announce([said, fit || (said && now)].filter(Boolean).join('. '))
  }
  function move(step: number) {
    setStart(round(Math.min(Math.max(draft!.start + step, 0), latest)))
  }
  const setStart = (start: number) => write({ ...draft!, start, at: clock(start) }, `시작 ${clock(start)}`)
  // 적는 중에는 조용히 반영하고, 칸을 떠날 때 모양을 맞추고 잘못된 것을 알린다
  function typeTime(at: string) {
    const next = { ...draft!, at }
    setDraft(badTime(next) ? next : { ...next, start: secondsOf(at)! })
  }
  function leaveTime() {
    if (!badTime(draft!)) setDraft({ ...draft!, at: clock(draft!.start) })
    if (wrong) announce(wrong)
  }
  function finish() {
    if (!drafted) return
    if (!drafted.text || wrong) { document.getElementById(badTime(draft!) ? 'line-start' : 'line-text')?.focus(); return announce(wrong || '나레이션을 적어 주세요.') }
    endTrial()
    save([...lines.filter((line) => line.id !== drafted.id), drafted], `${clock(drafted.start)} 나레이션을 저장했습니다.`)
    setSelected(drafted.id)
    setDraft(null)
    focus(drafted.id)
  }

  // ---- 들어 보기: 영상의 소리를 줄이고 그 자리에서 나레이션을 읽는다 ----
  const endTrial = useCallback(() => {
    if (!trial.current) return
    clearTimeout(trial.current.timer)
    trial.current = null
    setPlaying(null)
    stopSpeaking()
    if (player.current) { player.current.volume = volume.current; player.current.pause() }
  }, [])
  useEffect(() => endTrial, [endTrial]) // 화면을 떠나면 읽던 것도 멈춘다
  function listen(line: Line) {
    if (trial.current?.line.id === line.id) return endTrial()
    endTrial()
    setNote('')
    if (!line.text) return announce('나레이션을 적어 주세요.')
    const element = player.current
    // 영상이 제때 나오지 않아도 나레이션은 들려준다
    const timer = window.setTimeout(() => { if (trial.current?.line === line && !trial.current.said) { setNote('영상이 나오지 않아 나레이션만 들려줍니다.'); say() } }, 5000)
    trial.current = { line, said: false, timer }
    setPlaying(line.id)
    if (!element) return say()
    volume.current = element.volume
    element.currentTime = Math.max(0, line.start - 1.5)
    element.play().catch(() => { if (trial.current?.line === line) say() })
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
      <label htmlFor="line-text">나레이션</label>
      <textarea id="line-text" className="st-text st-area" rows={2} maxLength={LONGEST} autoFocus aria-describedby="line-fit" aria-invalid={(!!wrong && !badTime(draft)) || undefined} value={draft.text} onChange={(event) => write({ ...draft, text: event.target.value })} />
      <div className="st-row" role="group" aria-label="시작 시각">
        <label htmlFor="line-start">시작 시각</label>
        <input id="line-start" className="st-text st-time" autoComplete="off" aria-describedby="line-fit" aria-invalid={!!badTime(draft) || undefined} value={draft.at} onChange={(event) => typeTime(event.target.value)} onBlur={leaveTime} />
        <button type="button" className="button st-outline" onClick={() => setStart(here())}>영상 위치로 맞추기</button>
        <button type="button" className="button st-outline" onClick={() => move(-0.5)}>0.5초 일찍</button>
        <button type="button" className="button st-outline" onClick={() => move(0.5)}>0.5초 늦게</button>
      </div>
      <p id="line-fit" className={wrong ? 'field-error' : 'st-hint'}>{wrong || (drafted.text ? `읽는 데 약 ${drafted.length.toFixed(1)}초 걸립니다.` : '보지 않고도 알 수 있게 장면을 짧게 적어 주세요.')}</p>
      <div className="st-review-buttons">
        <button type="button" className="button primary" onClick={finish}>저장</button>
        <button type="button" className="button st-outline" onClick={() => listen(drafted)}>{playing === draft.id ? '그만 듣기' : '들어 보기'}</button>
        <button type="button" className="button st-outline" onClick={stopEdit}>취소</button>
      </div>
    </div>
  )
  const title = lines.length === 0 ? '나레이션이 없습니다' : left ? `확인할 나레이션 ${left}개` : off === lines.length ? '나레이션을 모두 뺐습니다' : '나레이션을 모두 확인했습니다'

  return (
    <>
      <p className="st-example"><b>안내</b><span>{USE_SAMPLE && '예시 나레이션입니다. '}고친 나레이션은 지금 이 브라우저에만 저장됩니다. 영상 소리에 넣는 기능은 준비 중입니다. [들어 보기]의 목소리는 방송에 나간 목소리와 다를 수 있습니다.</span></p>
      <div className="st-editor">
        <section className="st-editor-video" aria-labelledby="preview">
          <h2 id="preview" className="sr-only">영상</h2>
          {url ? <video ref={player} controls playsInline poster={video?.thumbnail_url ?? undefined} aria-label="편집하는 영상" onTimeUpdate={(event) => tick(event.currentTarget)} />
            : <p className="st-editor-empty">예시에는 영상이 없습니다 · {clock(time)}</p>}
        </section>
        <section className="st-editor-lines" aria-labelledby="narration">
          <div className="st-editor-inner">
            <div className="st-box-head">
              <h2 id="narration">{title}{off > 0 && off < lines.length && <span className="st-box-tag">뺀 나레이션 {off}개</span>}</h2>
              <span className="st-add-at">{!draft && <span className="st-hint">{clock(Math.min(latest, time))}에</span>}<button ref={addRef} type="button" className="button st-outline" onClick={add}>나레이션 추가</button></span>
            </div>
            {unsaved && <p className="field-error" role="alert">이 브라우저에 저장하지 못했습니다. 화면을 닫으면 고친 것이 사라집니다.</p>}
            {note ? <p className="field-error">{note}</p>
              : <p className="st-hint">{lines.length === 0 ? '영상을 원하는 곳에 멈추고 [나레이션 추가]를 누르면 직접 넣을 수 있습니다.' : left ? '들어 보고 맞으면 [이대로 쓰기], 틀리면 [고치기]를 누르세요.' : '더 고칠 곳이 있으면 줄을 눌러 고르세요.'}{first.filter((line) => line.original).length >= MOST && ` 방송에 나간 것 가운데 마지막 ${MOST}개입니다.`}</p>}
            <ul ref={list} className="st-editor-list" role="list">
              {draft?.isNew && <li className="st-cue now">{form}</li>}
              {lines.map((line) => {
                const now = draft ? draft.id === line.id : selected === line.id
                return (
                  <li key={line.id} className={now ? 'st-cue now' : 'st-cue'}>
                    <button ref={(node) => { rows.current[line.id] = node }} type="button" className="st-cue-pick" aria-pressed={now} onClick={() => choose(line)}>
                      <span className="st-cue-meta"><b>{clock(line.start)}</b> <span className={line.state === 'new' ? 'st-unsure' : 'st-done'}>{STATE[line.state]}</span> {line.original ? isEdited(line) && <span className="st-done">고침</span> : <span className="st-done">직접 더함</span>}</span>
                      {draft?.id !== line.id && <> {line.state === 'off' ? <del>{line.text}</del> : <span>{line.text}</span>}</>}
                    </button>
                    {draft?.id === line.id ? form : now && (
                      <div className="st-review-buttons">
                        {line.state === 'off' ? <button type="button" className="button st-outline" onClick={() => restore(line)}>다시 넣기</button> : (
                          <>
                            {line.state === 'new' && <button type="button" className="button primary" onClick={() => confirm(line)}>이대로 쓰기</button>}
                            <button type="button" className="button st-outline" onClick={() => listen(line)}>{playing === line.id ? '그만 듣기' : '들어 보기'}</button>
                            <button type="button" className="button st-outline" onClick={() => edit(line)}>고치기</button>
                            <button type="button" className="button st-outline" onClick={() => remove(line)}>빼기</button>
                          </>
                        )}
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        </section>
      </div>
      <Timeline lines={lines} end={end} limit={limit} time={time} selected={draft ? draft.id : selected} free={free} onSeek={seek} onChoose={choose} onPlace={place}>
        <button type="button" className="button st-outline" aria-disabled={!past.length || undefined} onClick={undo}>실행취소</button>
        <button type="button" className="button st-outline" aria-disabled={!future.length || undefined} onClick={redo}>재실행</button>
      </Timeline>
    </>
  )
}

const MAX_ZOOM = 64
const STEPS = [1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600] // 눈금 사이의 초

// 화면 아래의 타임라인. 누르면 그 시각으로 가고, 나레이션을 끌면 시작 시각이 바뀐다.
// 마우스로 빨리 찾는 용도이고 같은 일을 목록에서 키보드로 할 수 있어서, 막대는 화면 낭독기에 읽히지 않게 한다
function Timeline({ lines, end, limit, time, selected, free, onSeek, onChoose, onPlace, children }: {
  lines: Line[]
  end: number
  limit: number // 영상의 끝
  time: number
  selected?: string
  free: () => boolean // 글을 고치는 중이면 false
  onSeek: (time: number) => void
  onChoose: (line: Line) => void
  onPlace: (line: Line, start: number) => void
  children: ReactNode
}) {
  const [zoom, setZoom] = useState(1)
  const [drag, setDrag] = useState<{ id: string; x: number; scroll: number; start: number; far: boolean } | null>(null)
  const view = useRef<HTMLDivElement>(null)
  const track = useRef<HTMLDivElement>(null)
  const before = useRef(time)
  const anchor = useRef<{ seconds: number; x: number } | null>(null) // 배율을 바꿔도 화면의 같은 자리에 둘 시각
  const at = (seconds: number) => `${Math.min(100, (seconds / end) * 100)}%`
  const step = STEPS.find((seconds) => seconds >= end / zoom / 6) ?? 3600
  const secondsAt = (x: number) => (x / track.current!.offsetWidth) * end
  const inView = (seconds: number) => {
    const x = (seconds / end) * track.current!.offsetWidth - view.current!.scrollLeft
    return x >= 0 && x <= view.current!.clientWidth ? x : null
  }

  // 재생 위치가 화면 밖으로 막 나가거나 다른 곳으로 건너뛰면 따라간다.
  // 사용자가 스크롤해서 다른 곳을 보고 있거나 막대를 끄는 중이면 그대로 둔다
  useEffect(() => {
    const jumped = Math.abs(time - before.current) > 1.5
    const watched = inView(before.current) !== null
    before.current = time
    if (drag || inView(time) !== null || !(jumped || watched)) return
    view.current!.scrollLeft = (time / end) * track.current!.offsetWidth - view.current!.clientWidth * 0.2
  }, [time])
  useLayoutEffect(() => {
    if (anchor.current) view.current!.scrollLeft = (anchor.current.seconds / end) * track.current!.offsetWidth - anchor.current.x
  }, [zoom])
  function change(next: number) {
    const middle = view.current!.clientWidth / 2
    const x = inView(time)
    anchor.current = x === null ? { seconds: secondsAt(view.current!.scrollLeft + middle), x: middle } : { seconds: time, x }
    setZoom(next)
    announce(next === 1 ? '타임라인 전체를 봅니다.' : `타임라인을 ${next}배로 봅니다.`)
  }

  function grab(event: PointerEvent<HTMLElement>, line: Line) {
    if (event.button !== 0 || !free()) return
    event.currentTarget.setPointerCapture(event.pointerId)
    setDrag({ id: line.id, x: event.clientX, scroll: view.current!.scrollLeft, start: line.start, far: false })
  }
  function pull(event: PointerEvent<HTMLElement>, line: Line) {
    if (drag?.id !== line.id || line.state === 'off') return
    const by = event.clientX - drag.x + view.current!.scrollLeft - drag.scroll
    const far = drag.far || Math.abs(by) > 3
    if (far) setDrag({ ...drag, far, start: round(Math.min(Math.max(line.start + secondsAt(by), 0), Math.max(0, limit - line.length))) })
  }
  function drop(event: PointerEvent<HTMLElement>, line: Line) {
    if (!drag) return
    setDrag(null)
    if (drag.far && drag.start !== line.start) return onPlace(line, drag.start)
    // 막대가 아주 좁으면 서로 가리므로, 누른 자리에서 가장 가까이 시작하는 것을 고른다
    const box = event.currentTarget.getBoundingClientRect()
    const there = secondsAt(event.clientX - track.current!.getBoundingClientRect().left)
    onChoose(box.width > 6 ? line : lines.reduce((near, other) => (Math.abs(other.start - there) < Math.abs(near.start - there) ? other : near)))
  }

  return (
    <section className="st-timeline" aria-labelledby="timeline">
      <h2 id="timeline" className="sr-only">타임라인</h2>
      <div className="st-timeline-bar">
        <b className="st-timeline-now">{clock(time)}</b>
        {children}
        <span className="st-hint" aria-hidden="true">{drag?.far ? `옮길 시각 ${clock(drag.start)}` : lines.length > 0 && '막대를 끌면 시작 시각이 바뀝니다.'}</span>
        <span className="st-timeline-zoom" role="group" aria-label="타임라인 크기">
          <button type="button" className="button st-outline" aria-disabled={zoom === 1 || undefined} onClick={() => (zoom > 1 ? change(zoom / 2) : announce('더 축소할 수 없습니다.'))}>축소</button>
          <button type="button" className="button st-outline" aria-disabled={zoom === MAX_ZOOM || undefined} onClick={() => (zoom < MAX_ZOOM ? change(zoom * 2) : announce('더 확대할 수 없습니다.'))}>확대</button>
        </span>
      </div>
      <div className="st-timeline-body" aria-hidden="true">
        <div className="st-timeline-names"><span>영상</span><span>나레이션</span></div>
        <div ref={view} className="st-timeline-view" tabIndex={-1}>
          <div ref={track} className="st-timeline-track" style={{ width: `${zoom * 100}%` }} onClick={(event) => onSeek(round(Math.min(limit, secondsAt(event.clientX - event.currentTarget.getBoundingClientRect().left))))}>
            <div className="st-timeline-ruler">{Array.from({ length: Math.ceil(end / step) }, (_, i) => <span key={i} style={{ left: at(i * step) }}>{clock(i * step).split('.')[0]}</span>)}</div>
            <div className="st-timeline-row"><i className="video" style={{ width: at(limit) }} /></div>
            <div className="st-timeline-row">
              {lines.map((line) => (
                <i key={line.id} className={`line ${line.state}${line.id === selected ? ' now' : ''}`} title={line.text}
                  style={{ left: at(drag?.id === line.id ? drag.start : line.start), width: at(line.length) }} onClick={(event) => event.stopPropagation()}
                  onPointerDown={(event) => grab(event, line)} onPointerMove={(event) => pull(event, line)} onPointerUp={(event) => drop(event, line)} onPointerCancel={() => setDrag(null)}><span>{line.text}</span></i>
              ))}
            </div>
            <b className="st-playhead" style={{ left: at(time) }} />
          </div>
        </div>
      </div>
    </section>
  )
}
