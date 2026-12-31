import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { speak } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import { CAPTION_LINES, DESCRIPTION_LINES, VIDEOS } from './sample'
import { publishVideo, STUDIO_SAMPLE, uploadErrorText } from './studioApi'
import { Chips, Page } from './ui'

type Kind = 'description' | 'speech' | 'sound'
type Tab = 'check' | Kind
const KIND_TEXT: Record<Kind, string> = { description: '음성 해설', speech: '대사 자막', sound: '소리 자막' }
// AI가 자신 없다고 표시한 까닭(예시). 검수 API가 생기면 서버 값으로 바꾼다
const REASON: Record<string, string> = { d3: '물체 색', d5: '장면 바뀜', c3: '들린 말', c7: '소리 종류' }
interface Item { id: string; kind: Kind; at: string; text: string; unsure: boolean }
interface Check { approved: boolean; edited?: string }

const seconds = (at: string) => { const [m, s] = at.split(':').map(Number); return m * 60 + s }
const clock = (value: number) => `${Math.floor(value / 60)}:${String(value % 60).padStart(2, '0')}`
const ITEMS: Item[] = [
  ...DESCRIPTION_LINES.map((line) => ({ ...line, kind: 'description' as Kind, unsure: !!line.unsure })),
  ...CAPTION_LINES.map((line) => ({ ...line, kind: (line.sound ? 'sound' : 'speech') as Kind, unsure: !!line.unsure })),
].sort((a, b) => seconds(a.at) - seconds(b.at))
const LENGTH = seconds('12:40')
const VIEWERS = [['basic', '기본 시청자'], ['visual', '시각 지원 시청자'], ['hearing', '청각 지원 시청자']] as const

// AI 해설·자막 검수(Figma v0.7 6-2, 휴대폰 M5-1).
// 왼쪽: 시청자 상태별 미리보기와 해설·자막이 놓인 자리(타임라인). 오른쪽: AI가 자신 없는 곳부터 고치거나 승인한다.
// 승인한 줄만 공개한다. 검수 줄을 주고받는 API가 아직 없어 줄은 예시이고, 이 화면 안에서만 기억한다.
// [검수 마치고 게시]는 서버가 있으면 공개 API(POST /studio/videos/{id}/publish)를 부른다.
export default function ReviewPage() {
  const { id } = useParams()
  const { state } = useLocation()
  const navigate = useNavigate()
  const video = VIDEOS.find((item) => item.id === id)
  const title = video?.title ?? (state?.title as string | undefined) ?? '새 영상'
  const titleRef = usePage('해설⁠·⁠자막 검수')
  const [tab, setTab] = useState<Tab>('check')
  const [viewer, setViewer] = useState<(typeof VIEWERS)[number][0]>('basic')
  const [checks, setChecks] = useState<Record<string, Check>>({})
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [selected, setSelected] = useState<Item>(ITEMS.find((item) => item.unsure) ?? ITEMS[0])
  const [time, setTime] = useState(seconds(selected.at))
  const [busy, setBusy] = useState(false)
  const editRefs = useRef<Record<string, HTMLButtonElement | null>>({})
  const publishRef = useRef<HTMLButtonElement>(null)

  const textOf = (item: Item) => checks[item.id]?.edited ?? item.text
  const open = ITEMS.filter((item) => item.unsure && !checks[item.id]?.approved)
  const list = tab === 'check' ? open : ITEMS.filter((item) => item.kind === tab)
  const countOf = (kind: Kind) => ITEMS.filter((item) => item.kind === kind).length
  const left = ITEMS.filter((item) => !checks[item.id]?.approved).length
  const tabs: (readonly [Tab, string])[] = [['check', `확인 필요 ${open.length}`], ...(['description', 'speech', 'sound'] as Kind[]).map((kind) => [kind, `${KIND_TEXT[kind]} ${countOf(kind)}`] as const)]

  const set = (item: Item, check: Check) => setChecks((old) => ({ ...old, [item.id]: check }))
  function choose(item: Item) { setSelected(item); setTime(seconds(item.at)) }
  function approve(item: Item) {
    set(item, { ...checks[item.id], approved: true })
    announce(`${item.at} ${KIND_TEXT[item.kind]}을 승인했습니다.`)
    // [확인 필요]에서는 승인한 카드가 사라지므로, 초점을 다음 카드의 [고치기]로 옮긴다(없으면 [검수 마치고 게시])
    if (tab !== 'check') return
    const next = list[list.indexOf(item) + 1] ?? list[list.indexOf(item) - 1]
    if (next) choose(next)
    setTimeout(() => (next ? editRefs.current[next.id] : publishRef.current)?.focus())
  }
  function undo(item: Item) { set(item, { approved: false }); announce(`${item.at} ${KIND_TEXT[item.kind]}을 처음 문장으로 되돌렸습니다.`) }
  function startEdit(item: Item) { choose(item); setEditing(item.id); setDraft(textOf(item)) }
  function stopEdit(item: Item) { setEditing(null); setTimeout(() => editRefs.current[item.id]?.focus()) }
  function saveEdit(item: Item) {
    const text = draft.trim()
    if (!text) return void announce('문장을 입력해 주세요.')
    set(item, { approved: true, edited: text === item.text ? undefined : text })
    announce(`${item.at} ${KIND_TEXT[item.kind]}을 고쳐서 승인했습니다.`)
    stopEdit(item)
  }
  async function publish() {
    if (left > 0 && !window.confirm(STUDIO_SAMPLE ? `승인하지 않은 ${left}줄은 공개되지 않습니다. 게시할까요?` : '고치거나 승인한 내용은 저장되지 않고, AI가 만든 해설과 자막이 그대로 공개됩니다. 게시할까요?')) return
    if (!STUDIO_SAMPLE && id && !video && id !== 'new') {
      setBusy(true)
      try { await publishVideo(id) } catch (problem) { setBusy(false); return announce(uploadErrorText(problem)) }
    }
    navigate('/studio', { state: { published: { id: id ?? 'new', title, review: true } } })
  }

  // Figma의 단축키: J/L 5초 이동 · K 재생/멈춤 · A 승인 · E 고치기 (글을 쓰는 중이거나 창이 열려 있으면 쓰지 않는다)
  useEffect(() => {
    function key(event: KeyboardEvent) {
      const target = event.target as HTMLElement
      if (event.altKey || event.ctrlKey || event.metaKey || target.closest('input, textarea, select, dialog') || editing) return
      const name = event.key.toLowerCase()
      if (name === 'j' || name === 'l') setTime((value) => Math.max(0, Math.min(LENGTH, value + (name === 'j' ? -5 : 5))))
      else if (name === 'k') announce('미리보기 재생은 영상 연결 뒤에 됩니다.')
      else if (name === 'a') { if (!checks[selected.id]?.approved) approve(selected) }
      else if (name === 'e') startEdit(selected)
      else return
      event.preventDefault()
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  })

  const note = {
    basic: '기본 시청자: 자막⁠·⁠해설이 꺼진 상태로 시작합니다. 시청자가 [자막]⁠·⁠[해설] 버튼으로 켤 수 있습니다.',
    visual: `시각 지원 시청자: 대사가 없는 곳에서 음성 해설을 읽어 줍니다.${selected.kind === 'description' ? ` “${textOf(selected)}”` : ''}`,
    hearing: `청각 지원 시청자: 대사 자막과 소리 자막이 함께 보입니다.${selected.kind !== 'description' ? ` “${textOf(selected)}”` : ''}`,
  }[viewer]

  return (
    <Page title={title} titleRef={titleRef}
      example="아직 준비 중인 화면입니다. 아래 해설⁠·⁠자막은 예시이고, 고치거나 승인한 내용은 저장되지 않습니다. 게시하면 AI가 만든 해설⁠·⁠자막이 그대로 공개됩니다."
      sub={`AI가 만든 음성 해설 ${countOf('description')}개, 대사 자막 ${countOf('speech')}개, 소리 자막 ${countOf('sound')}개 · 확인 필요 ${open.length}곳`}
      actions={<button ref={publishRef} type="button" className="button primary" aria-disabled={busy} onClick={() => void publish()}>검수 마치고 게시</button>}>
      <div className="st-review">
        <section className="st-review-left" aria-labelledby="preview-title">
          <h2 id="preview-title" className="sr-only">미리보기</h2>
          <div className="st-review-screen">
            <Chips label="미리볼 시청자" options={VIEWERS} value={viewer} onChange={setViewer} />
            <span className="st-hint st-review-time-now">영상 미리보기 · {clock(time)}</span>
            <p className="st-review-note" aria-live="polite">{note}</p>
          </div>
          <button type="button" className="button st-soft st-review-listen" onClick={() => speak(textOf(selected))}>▶ 해설과 함께 미리 듣기</button>
          <div className="st-tracks" aria-hidden="true">
            {(['speech', 'sound', 'description'] as Kind[]).map((kind) => (
              <div key={kind} className="st-track">
                <span>{KIND_TEXT[kind]}</span>
                <div className={`st-track-line ${kind}`}>
                  {ITEMS.filter((item) => item.kind === kind).map((item) => <i key={item.id} className={item.id === selected.id ? 'now' : undefined} style={{ left: `${(seconds(item.at) / LENGTH) * 96}%` }} />)}
                  <b className="st-playhead" style={{ left: `${(time / LENGTH) * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
          <p className="st-hint">AI가 자신 없는 곳부터 보여 줍니다.{STUDIO_SAMPLE && ' 승인한 내용만 시청자에게 공개됩니다.'}</p>
        </section>

        <section className="st-review-right" aria-labelledby="lines-title">
          <h2 id="lines-title" className="sr-only">검수할 줄</h2>
          <Chips label="검수할 줄 보기" options={tabs} value={tab} onChange={(value) => { setTab(value); setEditing(null) }} />
          {list.length === 0 && <p className="st-soft-row">확인이 필요한 곳을 모두 승인했습니다. [검수 마치고 게시]를 누르면 공개됩니다.</p>}
          <ul className="st-review-list" role="list">
            {list.map((item) => {
              const check = checks[item.id]
              return (
                <li key={item.id} className={selected.id === item.id ? 'st-review-card now' : 'st-review-card'}>
                  <p className="st-review-meta">
                    <button type="button" className="st-review-time" aria-pressed={selected.id === item.id} onClick={() => choose(item)}>{item.at}<span className="sr-only"> 미리보기로 보기</span></button>
                    <span className={`st-kind ${item.kind}`}>{KIND_TEXT[item.kind]}</span>
                    {item.unsure && !check?.approved && <span className="st-unsure">AI 확신 낮음 · {REASON[item.id] ?? '확인 필요'}</span>}
                    {check?.approved && <span className="st-done">{check.edited ? '고쳐서 승인함' : '승인함'}</span>}
                  </p>
                  {editing === item.id ? (
                    <div className="st-review-edit">
                      <label className="sr-only" htmlFor={`edit-${item.id}`}>{item.at} {KIND_TEXT[item.kind]} 고치기</label>
                      <textarea id={`edit-${item.id}`} className="st-text st-area" rows={2} autoFocus value={draft} onChange={(event) => setDraft(event.target.value)} />
                      <div className="st-review-buttons">
                        <button type="button" className="button st-soft" onClick={() => stopEdit(item)}>취소</button>
                        <button type="button" className="button primary" onClick={() => saveEdit(item)}>저장하고 승인</button>
                      </div>
                    </div>
                  ) : (
                    <div className="st-review-body">
                      <p>{textOf(item)}</p>
                      <div className="st-review-buttons">
                        <button ref={(node) => { editRefs.current[item.id] = node }} type="button" className="button st-soft" onClick={() => startEdit(item)}>고치기<span className="sr-only">: {item.at} {KIND_TEXT[item.kind]}</span></button>
                        {check?.approved
                          ? <button type="button" className="button st-outline" onClick={() => undo(item)}>되돌리기<span className="sr-only">: {item.at}</span></button>
                          : <button type="button" className="button primary" onClick={() => approve(item)}>승인<span className="sr-only">: {item.at} {KIND_TEXT[item.kind]}</span></button>}
                      </div>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
          {tab === 'check' && <p className="st-soft-row st-hint">나머지 {left - open.length}줄도 [음성 해설]⁠·⁠[대사 자막]⁠·⁠[소리 자막]에서 같은 방식으로 고치거나 승인할 수 있습니다.</p>}
          <p className="st-hint">단축키: J/L 5초 이동 · K 재생/멈춤 · A 승인 · E 고치기</p>
        </section>
      </div>
    </Page>
  )
}
