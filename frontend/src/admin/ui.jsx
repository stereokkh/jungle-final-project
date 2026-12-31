import { useEffect, useRef, useState } from 'react'
import { AnnounceRegion } from '../a11y/announce'
import { useAdmin } from './api.js'
import { CAPTIONS, STATUS, TRACK } from './format.js'

// 화면의 제목. 탭 제목도 함께 바꾸고, 메뉴로 옮겨 왔으면 초점을 제목으로 보내요.
export function Head({ title, children, actions }) {
  const { moved } = useAdmin()
  const ref = useRef(null)
  useEffect(() => { document.title = `${title} - Audivia 관리자` }, [title])
  useEffect(() => {
    if (moved.current) {
      window.scrollTo(0, 0)
      ref.current.focus()
    }
    moved.current = true // 처음 열었을 때는 첫 Tab이 바로가기여야 해서 옮기지 않아요
  }, [moved])
  return (
    <div className="head">
      <div>
        <h1 ref={ref} tabIndex={-1}>{title}</h1>
        {children && <p>{children}</p>}
      </div>
      {actions}
    </div>
  )
}

export function Failure({ error, reload }) {
  return (
    <div role="alert" className="failure">
      {error && <><p>{error}</p>{reload && <Button onClick={() => reload()}>다시 시도</Button>}</>}
    </div>
  )
}

export const Button = ({ look = 'plain', ...props }) => <button type="button" className={`btn ${look}`} {...props} />
export const Badge = ({ tone, children }) => (tone ? <span className={`badge ${tone}`}>{children}</span> : <span className="quiet">{children}</span>)

export const StatusBadge = ({ video }) => <Badge tone={STATUS[video.status].tone}>{STATUS[video.status].name}</Badge>
export function TrackBadge({ video, track }) {
  const { name, tone } = (track === 'captions' ? CAPTIONS : TRACK)(video)
  return <Badge tone={tone}>{name}</Badge>
}

// choices: [값, 이름, 개수]. 개수는 없어도 돼요.
export function Chips({ label, choices, value, onChange }) {
  return (
    <div className="chips" role="group" aria-label={label}>
      {choices.map(([key, name, count]) => (
        <button key={key} type="button" className="chip" aria-pressed={key === value} onClick={() => onChange(key)}>
          {name}{count !== undefined && ` ${count.toLocaleString('ko-KR')}`}
        </button>
      ))}
    </div>
  )
}

export function Select({ label, choices, value, onChange }) {
  return (
    <select className="select" aria-label={label} value={value} onChange={(event) => onChange(event.target.value)}>
      {choices.map(([key, name]) => <option key={key} value={key}>{name}</option>)}
    </select>
  )
}

// 쓰기를 잠깐 멈추면 찾아요.
export function Search({ label, onChange }) {
  const timer = useRef()
  useEffect(() => () => clearTimeout(timer.current), [])
  return (
    <input
      type="search" className="search" aria-label={label} placeholder={label} maxLength={100}
      onChange={(event) => {
        const { value } = event.target
        clearTimeout(timer.current)
        timer.current = setTimeout(() => onChange(value.trim()), 300)
      }}
    />
  )
}

export function Stat({ name, value, bad, children }) {
  return (
    <div className="card stat">
      <span>{name}</span>
      <strong className={bad ? 'bad' : undefined}>{value}</strong>
      <small>{children}</small>
    </div>
  )
}

// columns: { name, width(px), right, show }. 첫 칸은 줄의 이름이고 남는 너비를 모두 써요.
export function Rows({ label, columns, rows, keyOf, foot, selected, empty = '조건에 맞는 것이 없습니다.' }) {
  const style = ({ width, right, indent }) => ({ width: width && `${width / 16}rem`, textAlign: right && 'right', paddingLeft: indent && '1.25rem' })
  if (!rows.length) return <p className="card empty">{empty}</p>
  return (
    <div className="rows" role="region" aria-label={label} tabIndex={0}>
      <table>
        <caption className="sr-only">{label}</caption>
        <thead><tr>{columns.map((column) => <th key={column.name} scope="col" style={style(column)}>{column.name}</th>)}</tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={keyOf(row)} data-on={(selected !== undefined && keyOf(row) === selected) || undefined}>
              {columns.map((column, i) => {
                const props = { key: column.name, style: { ...style(column), width: undefined } }
                const { key, ...rest } = props
                return i === 0 ? <th key={key} scope="row" {...rest}>{column.show(row)}</th> : <td key={key} {...rest}>{column.show(row)}</td>
              })}
            </tr>
          ))}
        </tbody>
        {foot && <tfoot><tr>{columns.map((column, i) => (i === 0 ? <th key={column.name} scope="row">{foot[0]}</th> : <td key={column.name} style={{ textAlign: 'right' }}>{foot[i]}</td>))}</tr></tfoot>}
      </table>
    </div>
  )
}

export const Name = ({ title, sub }) => <span className="name"><b>{title}</b><small>{sub}</small></span>

export function Pager({ page, next, onChange }) {
  if (page === 1 && !next) return null
  return (
    <nav className="pager" aria-label="쪽 이동">
      <Button aria-disabled={page === 1} onClick={() => page > 1 && onChange(page - 1)}>이전</Button>
      <b role="status">{page}쪽</b>
      <Button aria-disabled={!next} onClick={() => next && onChange(next)}>다음</Button>
    </nav>
  )
}

// 열리면 제목으로 초점이 가고, Esc나 취소로 닫으면 누른 버튼으로 돌아와요. <dialog>가 해 줘요.
export function Dialog({ title, onClose, children }) {
  const ref = useRef(null)
  const heading = useRef(null)
  useEffect(() => {
    if (!ref.current.open) ref.current.showModal()
    heading.current.focus()
  }, [])
  return (
    <dialog ref={ref} className="dialog" aria-labelledby="dialog-title" onClose={onClose}>
      <h2 id="dialog-title" ref={heading} tabIndex={-1}>{title}</h2>
      {children(() => ref.current.close())}
      <AnnounceRegion />
    </dialog>
  )
}

// 목록의 쪽과 거르는 값. 거르는 값을 바꾸면 1쪽으로 돌아가요.
export function useFilter(first) {
  const [filter, setFilter] = useState({ page: 1, ...first })
  const set = (changes) => setFilter((old) => ({ ...old, page: 1, ...changes }))
  const query = new URLSearchParams(Object.entries(filter).filter(([, value]) => value !== '' && value !== 'all'))
  return [filter, set, query]
}
