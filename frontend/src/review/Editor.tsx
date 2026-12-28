import { useEffect, useRef, useState } from 'react'
import { clock } from '../data/format'
import { attachHls } from '../features/player/attachHls'
import { saveTrack, type Line, type Track } from './api'

const KINDS = { dialogue: '대사', sfx: '효과음', bgm: '음악' }
const SHOWN = [['all', '모두'], ['sound', '효과음과 음악'], ['speech', '대사'], ['unsure', '확인 필요']] as const

type Props = {
  track: Track
  token: string
  busy: boolean
  run: (work: () => Promise<void>) => Promise<boolean>
  onSaved: (track: Track) => void
  onClose: () => void
}

export default function Editor({ track, token, busy, run, onSaved, onClose }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const headRef = useRef<HTMLHeadingElement>(null)
  const stopAt = useRef(Infinity) // 줄 하나만 들을 때 멈출 때(ms)
  const [edits, setEdits] = useState<Record<number, string | null>>({}) // 아직 저장하지 않은 것만 둔다
  const [reviewed, setReviewed] = useState(track.reviewed)
  const [shown, setShown] = useState<(typeof SHOWN)[number][0]>('all')
  const [current, setCurrent] = useState<number>()
  const [broken, setBroken] = useState(false)
  const [saved, setSaved] = useState('')

  const count = Object.keys(edits).length
  const dirty = count > 0 || reviewed !== track.reviewed
  const empty = Object.values(edits).some((text) => text !== null && !text.replace(/[[\]♬\s]/g, ''))

  useEffect(() => headRef.current?.focus(), [])
  useEffect(() => {
    if (!track.playbackUrl) return
    const stop = new AbortController()
    const fail = () => setBroken(true)
    attachHls(videoRef.current!, track.playbackUrl)(stop.signal, fail, () => {}).catch(fail) // 화질은 고르지 않는다
    return () => stop.abort()
  }, [track.playbackUrl])
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [dirty])

  const textOf = (line: Line) => (line.id in edits ? edits[line.id] : line.text)
  function edit(line: Line, text: string | null) {
    setSaved('')
    setEdits((old) => {
      const { [line.id]: _, ...rest } = old
      return text === line.text ? rest : { ...rest, [line.id]: text }
    })
  }
  function listen(line: Line) {
    const video = videoRef.current!
    video.currentTime = line.startMs / 1000
    stopAt.current = line.endMs
    void video.play().catch(() => {})
  }
  function follow() {
    const video = videoRef.current!
    const now = video.currentTime * 1000
    if (now >= stopAt.current) {
      if (now - stopAt.current < 1000) video.pause() // 직접 멀리 옮겼으면 그대로 튼다
      stopAt.current = Infinity
    }
    setCurrent(track.cues.findLast((line) => line.startMs <= now && now < line.endMs)?.id)
  }
  async function save() {
    const sent = Object.entries(edits).map(([id, text]) => ({ id: Number(id), text }))
    await run(async () => {
      const next = await saveTrack(token, track, sent, reviewed)
      setEdits({})
      setReviewed(next.reviewed)
      setSaved('저장했습니다.')
      onSaved(next)
    })
  }

  const unsure = track.cues.filter((line) => line.unsure)
  const lines = shown === 'unsure' ? unsure : track.cues.filter((line) => shown === 'all' || (shown === 'speech') === (line.cueType === 'dialogue'))
  return (
    <>
      <h2 ref={headRef} tabIndex={-1}>{track.title}</h2>
      <div className="review">
        <div className="review-side">
          {/* 자막은 옆 목록에 있다 */}
          <video ref={videoRef} controls playsInline onTimeUpdate={follow} aria-label="영상" />
          {(broken || !track.playbackUrl) && <p>영상을 재생하지 못합니다. 글은 고칠 수 있습니다.</p>}
          <label className="check"><input type="checkbox" checked={reviewed} disabled={busy} onChange={(event) => { setSaved(''); setReviewed(event.target.checked) }} />검수를 마침</label>
          <button type="button" disabled={busy || !dirty || empty} onClick={() => void save()}>저장</button>
          <p role="status">{empty ? '글이 빈 줄이 있습니다. 필요 없는 줄은 지우기를 누르세요.' : count ? `저장하지 않은 줄 ${count}개` : saved}</p>
          <button type="button" className="plain" disabled={busy} onClick={() => { if (!dirty || confirm('저장하지 않은 것이 사라집니다. 목록으로 갈까요?')) onClose() }}>목록으로</button>
        </div>
        <div>
          <fieldset>
            <legend>볼 자막</legend>
            {SHOWN.map(([value, label]) => <label key={value} className="check"><input type="radio" name="shown" checked={shown === value} onChange={() => setShown(value)} />{label}{value === 'unsure' && ` ${unsure.length}줄`}</label>)}
          </fieldset>
          <ul className="review-lines">
            {lines.map((line) => {
              const text = textOf(line)
              const time = clock(Math.floor(line.startMs / 1000))
              return (
                <li key={line.id}>
                  <div role="group" aria-label={`${time} ${KINDS[line.cueType]}`} className={line.id === current ? 'line now' : 'line'}>
                    <button type="button" className="plain" onClick={() => listen(line)}>{time} 듣기</button>
                    <span className="kind">{KINDS[line.cueType]}</span>
                    {text === null
                      ? <del>{line.text ?? line.aiText}</del>
                      : <input value={text} maxLength={200} disabled={busy} aria-label="자막 글" onChange={(event) => edit(line, event.target.value)} />}
                    {/* 같은 버튼을 그대로 써서 눌러도 초점이 사라지지 않는다 */}
                    <button type="button" className="plain" disabled={busy} onClick={() => edit(line, text === null ? line.text ?? line.aiText : null)}>{text === null ? '되살리기' : '지우기'}</button>
                    {line.unsure && <small className="unsure">확인 필요</small>}
                    {text !== null && text !== line.aiText && <small>AI가 쓴 글: {line.aiText}</small>}
                  </div>
                </li>
              )
            })}
          </ul>
        </div>
      </div>
    </>
  )
}
