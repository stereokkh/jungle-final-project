import { useEffect, useRef, useState, type ChangeEvent, type CSSProperties, type PointerEvent } from 'react'
import { announce } from '../../a11y/announce'
import type { Box, Detection } from '../../data/broadcast'
import { EMPTY, moveBox, MOST, nameProblem, newName, sideOf, withSide, type Side } from './boxes'
import { canGrabWindow, grabFrame, grabWindow } from './grabFrame'

type Kind = 'ocr' | 'pixel'
type Area = { id: string; kind: Kind | 'object'; index: number; name: string; box: Box; color: string }

const KINDS: Record<Kind, { title: string; word: string; hint: string; first: Box }> = {
  ocr: { title: '글자를 읽을 영역', word: '글자', hint: '점수판이나 채팅처럼 글자가 나오는 자리입니다. 없으면 화면 전체의 글자를 읽습니다.', first: [0.35, 0.4, 0.65, 0.5] },
  pixel: { title: '변화를 살필 영역', word: '변화', hint: '체력 막대처럼 바뀌면 알아야 하는 자리입니다. 정한 정도보다 많이 바뀌면 AI가 살핍니다.', first: [0.4, 0.8, 0.6, 0.86] },
}
const SIDES: [Side, string][] = [['left', '왼쪽'], ['top', '위'], ['width', '너비'], ['height', '높이']]
const EDGES = ['lt', 't', 'rt', 'r', 'rb', 'b', 'lb', 'l']
const COLORS = ['#ff8a8a', '#6bdc9d', '#7ab8ff', '#ffc247', '#6fe0e0', '#ffa8da', '#c3e36a', '#f0f0f0']

// 탐지 영역(ROI)을 그리는 곳. 마우스로 끌거나 아래 목록에 숫자로 적는다.
// 화면 위의 네모는 마우스 전용이고 낭독기에는 숨긴다. 같은 일을 목록의 입력 칸으로 모두 할 수 있다.
export default function DetectionEditor({ saved, liveUrl, onSave }: {
  saved: Detection | null
  liveUrl: string | null // 방송 중일 때만 있다
  onSave: (next: Detection | null) => Promise<string> // 실패하면 까닭을 돌려준다
}) {
  const [draft, setDraft] = useState(saved ?? EMPTY)
  const latest = useRef(draft)
  latest.current = draft
  const [dirty, setDirty] = useState(false)
  const [picked, setPicked] = useState('')
  const [busy, setBusy] = useState(false)
  const [grabbing, setGrabbing] = useState(false)
  const [hasPicture, setHasPicture] = useState(false)
  const [note, setNote] = useState<{ text: string; bad?: boolean }>({ text: '' })
  const canvas = useRef<HTMLCanvasElement>(null)
  const boxes = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [dirty])

  const tell = (text: string, bad = false) => { setNote({ text, bad }); announce(text) }
  function edit(change: (old: Detection) => Detection) {
    setDraft(change)
    setDirty(true)
    setNote({ text: '' })
  }

  const areas: Area[] = [
    ...(draft.object ? [{ id: 'object', kind: 'object' as const, index: 0, name: '물건', box: draft.object, color: '#d9a3ff' }] : []),
    ...(['ocr', 'pixel'] as const).flatMap((kind, at) => draft[kind].map(({ name, box }, index) =>
      ({ id: `${kind}-${index}`, kind, index, name, box, color: COLORS[(index + at * 3) % COLORS.length] }))),
  ]
  const setBox = ({ kind, index }: Pick<Area, 'kind' | 'index'>, box: Box) => edit((old) =>
    kind === 'object' ? { ...old, object: box } : { ...old, [kind]: old[kind].map((one, at) => (at === index ? { ...one, box } : one)) })

  // ---- 바탕 그림. 이 컴퓨터에서만 보이고 서버로 보내지 않는다 ----
  function draw(source: CanvasImageSource, width: number, height: number) {
    const board = canvas.current
    if (!board) return // 그림을 받는 사이에 다른 화면으로 갔다
    const small = Math.min(1, 1920 / width)
    board.width = Math.round(width * small)
    board.height = Math.round(height * small)
    board.getContext('2d')!.drawImage(source, 0, 0, board.width, board.height)
    setHasPicture(true)
  }
  async function openFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // 같은 그림을 다시 골라도 열리게 한다
    if (!file) return
    try {
      const picture = await createImageBitmap(file)
      draw(picture, picture.width, picture.height)
      picture.close()
      tell('캡처 그림을 불러왔습니다.')
    } catch {
      tell('그림을 열지 못했습니다. PNG나 JPG 파일을 골라 주세요.', true)
    }
  }
  async function grab(url: string) {
    setGrabbing(true)
    try {
      await grabFrame(url, draw)
      tell('방송 화면을 가져왔습니다.')
    } catch {
      tell('방송 화면을 가져오지 못했습니다. 캡처 그림을 불러와 주세요.', true)
    }
    setGrabbing(false)
  }

  async function pickWindow() {
    setGrabbing(true)
    try {
      await grabWindow(draw)
      tell('고른 창의 화면을 가져왔습니다.')
    } catch (error) {
      if (!(error instanceof DOMException && error.name === 'NotAllowedError')) tell('창의 화면을 가져오지 못했습니다. 캡처 그림을 불러와 주세요.', true)
    }
    setGrabbing(false)
  }

  // ---- 고치기 ----
  function add(kind: Kind) {
    const { word, first } = KINDS[kind]
    const index = draft[kind].length
    const down = (index % 5) * 0.07 * (kind === 'pixel' ? -1 : 1) // 겹쳐서 하나로 보이지 않게 한다
    const one = { name: newName(draft[kind].map(({ name }) => name), word), box: [first[0], first[1] + down, first[2], first[3] + down] as Box }
    edit((old) => (kind === 'ocr' ? { ...old, ocr: [...old.ocr, one] } : { ...old, pixel: [...old.pixel, { ...one, percent: 30 }] }))
    setPicked(`${kind}-${index}`)
    setTimeout(() => {
      const input = list.current?.querySelector<HTMLInputElement>(`#area-${kind}-${index}`)
      input?.focus()
      input?.select()
    })
    announce(`${one.name} 영역을 추가했습니다.`)
  }
  function remove(kind: Kind, index: number) {
    const { name } = draft[kind][index]
    edit((old) => ({ ...old, [kind]: old[kind].filter((_, at) => at !== index) }))
    setPicked('')
    announce(`${name} 영역을 지웠습니다.`)
    list.current?.querySelector<HTMLElement>(`#add-${kind}`)?.focus() // 누른 버튼이 사라지므로 초점을 옮긴다
  }
  function drag(event: PointerEvent<HTMLElement>, area: Area) {
    if (event.button || busy) return
    event.preventDefault()
    setPicked(area.id)
    const target = event.currentTarget
    const edge = (event.target as HTMLElement).dataset.edge ?? ''
    const whole = boxes.current!.getBoundingClientRect()
    const { clientX, clientY, pointerId } = event
    target.setPointerCapture(pointerId)
    target.onpointermove = (move) => setBox(area, moveBox(area.box, edge, (move.clientX - clientX) / whole.width, (move.clientY - clientY) / whole.height))
    target.onpointerup = target.onpointercancel = () => { target.onpointermove = null }
  }
  async function save() {
    if (busy) return
    if (!dirty) return tell('바뀐 것이 없습니다.')
    for (const kind of ['ocr', 'pixel'] as const) {
      const names = draft[kind].map(({ name }) => name)
      const wrong = names.findLastIndex((_, index) => nameProblem(names, index)) // 겹치면 나중에 넣은 쪽으로 간다
      if (wrong >= 0) {
        list.current?.querySelector<HTMLElement>(`#area-${kind}-${wrong}`)?.focus()
        return tell(nameProblem(names, wrong), true)
      }
    }
    setBusy(true)
    const empty = !draft.ocr.length && !draft.pixel.length && !draft.object
    const problem = await onSave(empty ? null : draft)
    setBusy(false)
    if (problem) return tell(problem, true)
    if (latest.current !== draft) return tell('저장했습니다. 저장하는 동안 고친 것은 다시 저장해 주세요.')
    setDirty(false)
    tell(liveUrl ? '저장했습니다. 지금 방송에는 20초쯤 안에 적용됩니다.' : '저장했습니다. 다음 방송부터 이 영역을 살핍니다.')
  }
  // 저장하면 서버가 다듬은 이름이 돌아온다. 고치는 중이면 덮어쓰지 않는다.
  useEffect(() => { if (!dirty) setDraft(saved ?? EMPTY) }, [saved, dirty])

  const sides = (area: Area) => (
    <div className="area-sides">
      {SIDES.map(([side, label]) => (
        <NumberField key={side} label={`${label}(%)`} name={`${area.name} ${label}(%)`} value={Math.round(sideOf(area.box, side) * 1000) / 10} step={0.5} min={0} max={100}
          onChange={(value) => setBox(area, withSide(area.box, side, value / 100))} />
      ))}
    </div>
  )

  return (
    <div className="detection">
      <div className="row">
        {liveUrl && <button type="button" className="button outline" aria-disabled={grabbing || undefined} onClick={() => { if (!grabbing) void grab(liveUrl) }}>{grabbing ? '방송 화면을 가져오는 중' : '방송 화면 가져오기'}</button>}
        {!liveUrl && canGrabWindow && <button type="button" className="button outline" aria-disabled={grabbing || undefined} onClick={() => { if (!grabbing) void pickWindow() }}>{grabbing ? '창의 화면을 가져오는 중' : '게임 창에서 가져오기'}</button>}
        <label className="button outline file-button">캡처 그림 불러오기<input type="file" accept="image/*" className="sr-only" onChange={(event) => void openFile(event)} /></label>
      </div>
      <p className="hint">{!liveUrl && 'OBS에 보이는 것과 같은 화면을 골라야 자리가 맞습니다. '}그림은 자리를 맞추는 데만 쓰고 서버로 보내지 않습니다.</p>

      <div className="detection-screen" aria-hidden="true">
        <canvas ref={canvas} width={1280} height={720} />
        {!hasPicture && <p>{liveUrl ? '방송 화면을' : '게임 창이나 캡처 그림을'} 가져오면 그 위에 영역을 그릴 수 있습니다.</p>}
        <div ref={boxes} className="detection-boxes">
          {areas.map((area) => (
            <div key={area.id} className={`detection-box${area.id === picked ? ' on' : ''}${area.kind === 'object' ? ' wide' : ''}${area.box[1] < 0.05 ? ' low' : ''}`}
              style={{ '--box': area.color, left: `${area.box[0] * 100}%`, top: `${area.box[1] * 100}%`, width: `${sideOf(area.box, 'width') * 100}%`, height: `${sideOf(area.box, 'height') * 100}%` } as CSSProperties}
              onPointerDown={(event) => drag(event, area)}>
              <b>{area.name}</b>
              {EDGES.map((edge) => <i key={edge} data-edge={edge} />)}
            </div>
          ))}
        </div>
      </div>

      <div ref={list}>
        {(['ocr', 'pixel'] as const).map((kind) => {
          const { title, hint } = KINDS[kind]
          const names = draft[kind].map(({ name }) => name)
          return (
            <section key={kind} aria-labelledby={`title-${kind}`}>
              <h3 id={`title-${kind}`}>{title} {names.length}개</h3>
              <p className="hint">{hint}</p>
              <ul role="list" className="area-list">
                {areas.filter((area) => area.kind === kind).map((area) => {
                  const problem = nameProblem(names, area.index)
                  return (
                    <li key={area.id} className={area.id === picked ? 'on' : undefined} onFocus={() => setPicked(area.id)}>
                      <div className="area-name">
                        <i style={{ background: area.color }} aria-hidden="true" />
                        <label>
                          <span>이름</span>
                          <input id={`area-${area.id}`} value={area.name} maxLength={20} aria-invalid={problem ? true : undefined} aria-describedby={problem ? `problem-${area.id}` : undefined}
                            onChange={(event) => { const name = event.target.value; edit((old) => ({ ...old, [kind]: old[kind].map((one, at) => (at === area.index ? { ...one, name } : one)) })) }} />
                        </label>
                        {kind === 'pixel' && (
                          <NumberField label="바뀐 정도(%)" name={`${area.name} 바뀐 정도(%)`} value={draft.pixel[area.index].percent} step={1} min={1} max={100}
                            onChange={(value) => edit((old) => ({ ...old, pixel: old.pixel.map((one, at) => (at === area.index ? { ...one, percent: Math.round(value) } : one)) }))} />
                        )}
                        <button type="button" className="button" aria-label={`${area.name} 지우기`} onClick={() => remove(kind, area.index)}>지우기</button>
                      </div>
                      {problem && <p id={`problem-${area.id}`} className="field-error">{problem}</p>}
                      {sides(area)}
                    </li>
                  )
                })}
              </ul>
              <button type="button" id={`add-${kind}`} className="button outline" aria-disabled={names.length >= MOST || undefined}
                onClick={() => (names.length >= MOST ? tell(`${MOST}개까지 넣을 수 있습니다.`, true) : add(kind))}>+ {title} 추가</button>
            </section>
          )
        })}

        <section aria-labelledby="title-object">
          <h3 id="title-object">물건을 찾을 영역</h3>
          <label className="check">
            <input type="checkbox" checked={draft.object !== null}
              onChange={(event) => { const on = event.target.checked; edit((old) => ({ ...old, object: on ? [0.1, 0.1, 0.9, 0.9] as Box : null })); setPicked(on ? 'object' : '') }} />
            <span>정한 영역 안에서만 사람과 물건 찾기</span>
          </label>
          {draft.object ? sides({ id: 'object', kind: 'object', index: 0, name: '물건', box: draft.object, color: '' }) : <p className="hint">지금은 화면 전체에서 찾습니다.</p>}
        </section>
      </div>

      <div className="row broadcast-save">
        <button type="button" className="button primary" aria-disabled={busy || !dirty || undefined} onClick={() => void save()}>{busy ? '저장하는 중' : '탐지 영역 저장'}</button>
        <button type="button" className="button" aria-disabled={busy || areas.length === 0 || undefined} onClick={() => { if (busy || areas.length === 0) return; edit(() => EMPTY); announce('영역을 모두 비웠습니다. 저장해야 적용됩니다.') }}>모두 비우기</button>
        <span className={note.bad ? 'field-error' : 'hint'}>{note.text || (dirty ? '저장하지 않은 변경이 있습니다.' : '')}</span>
      </div>
    </div>
  )
}

// 적는 동안에는 적은 글을 그대로 두고, 칸을 떠날 때 실제 값으로 맞춘다.
function NumberField({ label, name, value, step, min, max, onChange }: { label: string; name: string; value: number; step: number; min: number; max: number; onChange: (value: number) => void }) {
  const [text, setText] = useState<string | null>(null) // null이면 고치는 중이 아니다
  return (
    <label className="area-number">
      <span>{label}</span>
      <input type="number" aria-label={name} step={step} min={min} max={max} value={text ?? value}
        onChange={(event) => {
          setText(event.target.value)
          const next = event.target.valueAsNumber
          if (next >= min && next <= max) onChange(next)
        }}
        onBlur={() => setText(null)} />
    </label>
  )
}
