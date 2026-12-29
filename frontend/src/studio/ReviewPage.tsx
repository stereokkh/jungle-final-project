import { useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { StudioTitle } from './Parts'
import { CAPTION_LINES, DESCRIPTION_LINES, type Line, VIDEOS } from './sample'

type Kind = 'description' | 'caption'
const KIND_TEXT: Record<Kind, string> = { description: '해설', caption: '자막' }
interface Check { approved: boolean; edited?: string }

// AI 해설·자막 검수(Figma v0.7). 줄마다 고치거나 승인하고, 모두 승인하면 게시한다.
// 고친 뒤 승인한 줄은 고친 문장을 보여 준다(v0.7에서 원래 문장이 보이던 문제를 여기서는 바로잡았다).
// 검수 저장 API가 아직 없어 이 화면 안에서만 기억한다.
export default function ReviewPage() {
  const { id } = useParams()
  const { state } = useLocation()
  const navigate = useNavigate()
  const video = VIDEOS.find((item) => item.id === id)
  const title = video?.title ?? (state?.title as string | undefined) ?? '새 영상'
  const titleRef = usePage('해설⁠·⁠자막 검수')
  const [kind, setKind] = useState<Kind>('description')
  const [checks, setChecks] = useState<Record<string, Check>>({})
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [selected, setSelected] = useState<Line>(DESCRIPTION_LINES[0])
  const lineRefs = useRef<Record<string, HTMLButtonElement | null>>({})

  const lines = kind === 'description' ? DESCRIPTION_LINES : CAPTION_LINES
  const all = [...DESCRIPTION_LINES, ...CAPTION_LINES]
  const done = (list: Line[]) => list.filter((line) => checks[line.id]?.approved).length
  const left = all.length - done(all)
  const textOf = (line: Line) => checks[line.id]?.edited ?? line.text

  const set = (line: Line, check: Check) => setChecks((old) => ({ ...old, [line.id]: check }))
  function approve(line: Line) { set(line, { ...checks[line.id], approved: true }); announce(`${line.at} 줄을 승인했습니다.`) }
  function undo(line: Line) { set(line, { approved: false }); announce(`${line.at} 줄을 처음 문장으로 되돌렸습니다.`) }
  function startEdit(line: Line) { setEditing(line.id); setDraft(textOf(line)); setSelected(line) }
  function saveEdit(line: Line) {
    const text = draft.trim()
    if (!text) return void announce('문장을 입력해 주세요.')
    set(line, { approved: true, edited: text === line.text ? undefined : text })
    setEditing(null)
    announce(`${line.at} 줄을 고쳐서 승인했습니다.`)
    setTimeout(() => lineRefs.current[line.id]?.focus())
  }
  function cancelEdit(line: Line) { setEditing(null); setTimeout(() => lineRefs.current[line.id]?.focus()) }
  function approveRest() {
    setChecks((old) => Object.fromEntries(all.map((line) => [line.id, { ...old[line.id], approved: true }])))
    announce(`남은 ${left}줄을 모두 승인했습니다.`)
  }
  function publish() {
    if (left > 0) return void announce(`아직 승인하지 않은 줄이 ${left}개 있습니다.`)
    navigate(`/studio/done/${id}`, { state: { title, review: true, lines: all.length } })
  }

  return (
    <div className="studio-page">
      <StudioTitle title="해설⁠·⁠자막 검수" titleRef={titleRef} />
      <p className="studio-sub">{title}</p>

      <div className="studio-columns">
        <div>
          <section className="panel" aria-labelledby="lines-title">
            <h2 id="lines-title" className="sr-only">검수할 줄</h2>
            <div className="studio-filter" role="group" aria-label="검수할 종류">
              {(['description', 'caption'] as Kind[]).map((value) => {
                const list = value === 'description' ? DESCRIPTION_LINES : CAPTION_LINES
                return (
                  <button key={value} type="button" className="chip" aria-pressed={kind === value} onClick={() => { setKind(value); setEditing(null); setSelected(list[0]) }}>
                    {kind === value && <Icon name="check" />}{KIND_TEXT[value]} {done(list)}/{list.length}
                  </button>
                )
              })}
            </div>
            <p className="hint">AI가 자신 없다고 표시한 줄부터 확인해 주세요. 승인한 줄만 공개됩니다.</p>
            <ol className="review-list">
              {lines.map((line) => {
                const check = checks[line.id]
                return (
                  <li key={line.id} className={selected.id === line.id ? 'review-line current' : 'review-line'}>
                    <span className="review-at">{line.at}</span>
                    {editing === line.id ? (
                      <div className="review-edit">
                        <label className="sr-only" htmlFor={`edit-${line.id}`}>{line.at} {KIND_TEXT[kind]} 고치기</label>
                        <textarea id={`edit-${line.id}`} className="field area" rows={2} autoFocus value={draft} onChange={(event) => setDraft(event.target.value)} />
                        <div className="review-actions">
                          <button type="button" className="button primary small" onClick={() => saveEdit(line)}>저장하고 승인</button>
                          <button type="button" className="button plain small" onClick={() => cancelEdit(line)}>취소</button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <button ref={(node) => { lineRefs.current[line.id] = node }} type="button" className="review-text" aria-pressed={selected.id === line.id} onClick={() => setSelected(line)}>
                          {textOf(line)}
                          <span className="sr-only">, 미리보기에 보이기</span>
                        </button>
                        <div className="review-meta">
                          {check?.approved
                            ? <span className="state state-ready"><Icon name="check" /><span>{check.edited ? '고쳐서 승인함' : '승인함'}</span></span>
                            : line.unsure
                              ? <span className="state state-review"><Icon name="flag" /><span>AI가 자신 없음</span></span>
                              : <span className="state state-making"><Icon name="edit" /><span>확인 전</span></span>}
                          <div className="review-actions">
                            <button type="button" className="button plain small" onClick={() => startEdit(line)}>고치기<span className="sr-only">: {line.at}</span></button>
                            {check?.approved
                              ? <button type="button" className="button plain small" onClick={() => undo(line)}>되돌리기<span className="sr-only">: {line.at}</span></button>
                              : <button type="button" className="button outline small" onClick={() => approve(line)}>승인<span className="sr-only">: {line.at}</span></button>}
                          </div>
                        </div>
                      </>
                    )}
                  </li>
                )
              })}
            </ol>
          </section>
        </div>

        <div>
          <section className="panel" aria-labelledby="preview-title">
            <h2 id="preview-title">미리보기</h2>
            <div className="preview-screen">
              <span className="preview-time">{selected.at}</span>
              <p className="preview-line">{kind === 'description' ? `해설: ${textOf(selected)}` : textOf(selected)}</p>
            </div>
            <p className="hint">{kind === 'description' ? '시각 지원을 켠 시청자에게는 이 문장을 대사가 없는 곳에서 읽어 줍니다.' : '자막을 켠 시청자에게 이렇게 보입니다.'}</p>
          </section>
          <section className="panel" aria-labelledby="publish-title">
            <h2 id="publish-title">게시</h2>
            <p>해설 {done(DESCRIPTION_LINES)}/{DESCRIPTION_LINES.length}줄, 자막 {done(CAPTION_LINES)}/{CAPTION_LINES.length}줄 승인했습니다.</p>
            <p className="hint">{left > 0 ? `${left}줄이 남았습니다. 모두 승인하면 게시할 수 있습니다.` : '모두 승인했습니다.'}</p>
            <div className="button-row">
              {left > 0 && <button type="button" className="button outline" onClick={approveRest}>남은 {left}줄 모두 승인</button>}
              <button type="button" className="button primary" aria-disabled={left > 0} onClick={publish}>게시하기</button>
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
