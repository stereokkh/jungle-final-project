import { useId, useState, type ReactNode, type RefObject } from 'react'
import { announce } from '../a11y/announce'
import { speak } from '../a11y/speech'
import Switch from '../a11y/Switch'
import { STUDIO_SAMPLE } from './studioApi'

// 스트리머 페이지(Figma 「스트리머 페이지」 2026-12-23)의 화면들이 함께 쓰는 부품.
// 화면 모양은 Figma를 따르고, 색과 크기는 base.css의 이름만 쓴다.

// 실서비스(서버 주소가 있을 때)에서 예시 자료를 진짜로 알지 않게 알리는 줄. 서버 없이 화면만 보는 모드에는 넣지 않는다.
// 그 화면의 API가 연결되면 지운다. 제목(h1)의 aria-describedby로 묶어 화면을 열면 제목 다음에 바로 읽힌다.
export function ExampleNote({ id, children = '아직 준비 중인 화면입니다. 여기 나오는 이름과 숫자는 예시이고, 실제 채널 정보가 아닙니다.' }: { id: string; children?: ReactNode }) {
  return STUDIO_SAMPLE ? null : <p id={id} className="st-example"><b>예시</b>{children}</p>
}

// 화면 제목 줄: 제목 · 한 줄 설명 · 오른쪽 끝 버튼
export function Page({ title, titleRef, sub, actions, example, real = false, children }: {
  title: string
  titleRef: RefObject<HTMLHeadingElement | null>
  sub?: ReactNode
  actions?: ReactNode
  example?: string // 예시 안내를 이 화면에 맞게 바꿀 때
  real?: boolean // 서버와 이어진 화면이라 예시 안내가 필요 없을 때
  children: ReactNode
}) {
  const exampleId = useId()
  return (
    <div className="st-page">
      <div className="st-head">
        <div>
          <h1 ref={titleRef} tabIndex={-1} aria-describedby={STUDIO_SAMPLE || real ? undefined : exampleId}>{title}</h1>
          {sub && <p className="st-sub">{sub}</p>}
        </div>
        {actions && <div className="st-actions">{actions}</div>}
      </div>
      {!real && <ExampleNote id={exampleId}>{example}</ExampleNote>}
      {children}
    </div>
  )
}

// 화면 내용을 한 문장으로 소리 내어 읽어 주는 줄
export function Listen({ text }: { text: string }) {
  return (
    <div className="st-listen">
      <p>{text}</p>
      <button type="button" className="button primary" onClick={() => speak(text)}>듣기<span className="sr-only">: {text}</span></button>
    </div>
  )
}

// 숫자 카드 줄. [이름, 값, 아래 설명]
export function Stats({ items }: { items: [string, string, string?][] }) {
  return (
    <dl className={`st-stats n${items.length}`}>
      {items.map(([label, value, note]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd className="st-value">{value}</dd>
          {note && <dd className="st-note">{note}</dd>}
        </div>
      ))}
    </dl>
  )
}

// 하나만 고르는 칩. 고른 것은 ✓와 채운 색으로 보이고 aria-pressed로 읽힌다
export function Chips<T extends string>({ label, shown = false, options, value, onChange }: {
  label?: string
  shown?: boolean // 칩 앞에 이름을 글자로도 보여 줄지(목록 위 「보기」, 「순서」처럼)
  options: readonly (readonly [T, string])[]
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div className="st-chips" role="group" aria-label={label}>
      {shown && <span className="st-chips-label" aria-hidden="true">{label}</span>}
      {options.map(([key, name]) => (
        <button key={key} type="button" className="st-chip" aria-pressed={value === key} onClick={() => onChange(key)}>{name}</button>
      ))}
    </div>
  )
}

// 회색 바탕의 상자. title은 h2가 된다
export function Box({ title, tag, actions, sub, className = '', children }: {
  title?: string
  tag?: ReactNode // 제목 옆 작은 글
  actions?: ReactNode
  sub?: ReactNode
  className?: string
  children?: ReactNode
}) {
  const id = useId()
  return (
    <section className={`st-box ${className}`} aria-labelledby={title ? id : undefined}>
      {(title || actions) && (
        <div className="st-box-head">
          {title && <h2 id={id}>{title}{tag && <span className="st-box-tag">{tag}</span>}</h2>}
          {actions && <div className="st-actions">{actions}</div>}
        </div>
      )}
      {sub && <p className="st-box-sub">{sub}</p>}
      {children}
    </section>
  )
}

// 막대그래프. 막대는 그림이라 낭독기에는 숨기고, [표로 보기]를 누르면 같은 숫자를 표로 보여 준다
export function Bars({ title, value, data, className = '' }: { title: string; value?: string; data: [string, number, string][]; className?: string }) {
  const [table, setTable] = useState(false)
  const max = Math.max(...data.map(([, value]) => value))
  return (
    <Box title={title} className={`st-bars ${className}`} actions={
      <button type="button" className="button st-outline" aria-pressed={table} onClick={() => setTable(!table)}>표로 보기</button>
    }>
      {value && <p className="st-bars-value">{value}</p>}
      {table ? (
        <table className="st-table compact">
          <thead><tr><th scope="col">기간</th><th scope="col">값</th></tr></thead>
          <tbody>{data.map(([label, , text]) => <tr key={label}><th scope="row">{label}</th><td>{text}</td></tr>)}</tbody>
        </table>
      ) : (
        <div className="st-chart" aria-hidden="true">
          {data.map(([label, value, text]) => (
            <div key={label} className="st-bar">
              <span className="st-bar-track">
                <span className="st-bar-fill" style={{ height: `${Math.max(6, (value / max) * 100)}%` }}>
                  <span className="st-bar-value">{text}</span>
                </span>
              </span>
              <span className="st-bar-label">{label}</span>
            </div>
          ))}
        </div>
      )}
      {!table && <p className="sr-only">막대그래프입니다. 숫자는 [표로 보기]를 누르면 표로 읽을 수 있습니다.</p>}
    </Box>
  )
}

// 비율 목록 상자 (예: 방송을 찾아온 길)
export function Ratios({ title, sub, rows }: { title: string; sub: string; rows: [string, string][] }) {
  return (
    <Box title={title} sub={sub} className="st-ratios">
      <ul className="st-rows-plain">
        {rows.map(([name, value]) => <li key={name}><span>{name}</span><b>{value}</b></li>)}
      </ul>
    </Box>
  )
}

// 흰 줄 하나에 이름 · 설명 · 스위치
export function SwitchRow({ title, hint, checked, onChange }: { title: string; hint?: string; checked: boolean; onChange: () => void }) {
  return (
    <div className="st-switch-row">
      <div><b>{title}</b>{hint && <p className="st-hint">{hint}</p>}</div>
      <Switch label={title} checked={checked} onChange={onChange} />
    </div>
  )
}

// 스위치 여러 개를 한 번에 다룬다
export function useToggles<K extends string>(first: Record<K, boolean>) {
  const [values, setValues] = useState(first)
  const flip = (key: K) => setValues((old) => ({ ...old, [key]: !old[key] }))
  return [values, flip] as const
}

// 쪽 넘기기. 예시 자료라 쪽은 바뀌지 않고 알림만 한다
export function Pager({ total, note }: { total: string; note?: ReactNode }) {
  return (
    <div className="st-pager">
      {note && <p className="st-hint">{note}</p>}
      <div className="st-pager-buttons">
        <button type="button" className="button st-outline" onClick={() => announce('첫 쪽입니다.')}>이전 쪽</button>
        <span>1 / {total}</span>
        <button type="button" className="button st-outline" onClick={() => announce('예시 자료라 다음 쪽은 아직 없습니다.')}>다음 쪽</button>
      </div>
    </div>
  )
}

// 검색 칸 (목록 위)
export function Find({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <input className="st-find" type="search" aria-label={label} placeholder={label} value={value} onChange={(event) => onChange(event.target.value)} />
  )
}

// 썸네일 자리
export const Thumb = () => <span className="st-thumb" aria-hidden="true" />

// 누르면 결과만 알리는 버튼 (예시 화면에서 아직 서버가 없는 동작)
export function Act({ label, done, className = 'button st-outline', name }: { label: string; done: string; className?: string; name?: string }) {
  return (
    <button type="button" className={className} onClick={() => announce(done)}>
      {label}{name && <span className="sr-only">: {name}</span>}
    </button>
  )
}
