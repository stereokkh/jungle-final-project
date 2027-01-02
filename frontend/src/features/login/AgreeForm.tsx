import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { announce } from '../../a11y/announce'
import { usePage } from '../../a11y/usePage'
import { TERMS, type Term } from '../../data/terms'
import { TermPage } from '../account/fields'

const REQUIRED = TERMS.filter((term) => term.required)
const OPTIONAL = TERMS.filter((term) => !term.required)

type Props = { from: string; problem?: string; note?: string; onAgree: (agreed: string[]) => void }

// 처음 로그인한 사람에게만 보여 주는 약관 동의
export default function AgreeForm({ from, problem, note, onAgree }: Props) {
  const titleRef = usePage('약관 동의')
  const [agreed, setAgreed] = useState<string[]>([])
  const [checked, setChecked] = useState(false) // 한 번이라도 [동의하고 시작하기]를 눌렀는지
  const formRef = useRef<HTMLFormElement>(null)
  const missing = REQUIRED.filter(({ id }) => !agreed.includes(id))

  function toggle(id: string) {
    setAgreed(agreed.includes(id) ? agreed.filter((item) => item !== id) : [...agreed, id])
  }
  function toggleRequired() {
    const all = missing.length > 0
    setAgreed([...agreed.filter((id) => OPTIONAL.some((term) => term.id === id)), ...(all ? REQUIRED.map(({ id }) => id) : [])])
    announce(all ? `필수 ${REQUIRED.length}개에 모두 동의했습니다.` : `필수 ${REQUIRED.length}개의 동의를 풀었습니다.`)
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    setChecked(true)
    if (missing.length > 0) {
      // 빠뜨린 첫 항목으로 초점을 옮긴다. 까닭은 그 항목의 설명으로 함께 읽힌다.
      requestAnimationFrame(() => formRef.current?.querySelector<HTMLElement>(`#term-${missing[0].id}`)?.focus())
      return
    }
    onAgree(agreed)
  }

  const row = (term: Term) => {
    const wrong = checked && term.required && !agreed.includes(term.id)
    return (
      <li key={term.id} className="term">
        <label className="check">
          <input id={`term-${term.id}`} type="checkbox" checked={agreed.includes(term.id)} aria-required={term.required} aria-invalid={wrong || undefined}
            aria-describedby={`${wrong ? `wrong-${term.id} ` : ''}short-${term.id}`} onChange={() => toggle(term.id)} />
          <span><b>{term.name}</b> <em>{term.required ? '필수' : '선택'}</em></span>
        </label>
        <p id={`short-${term.id}`}>{term.short}</p>
        {wrong && <p id={`wrong-${term.id}`} className="form-error">꼭 필요한 항목입니다. 동의해야 로그인할 수 있습니다.</p>}
        {term.details.length > 0 && (
          <details>
            <summary>{term.name} 자세히 보기</summary>
            <dl>{term.details.map(({ name, text }) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
            {term.page && <TermPage page={term.page} />}
          </details>
        )}
      </li>
    )
  }

  return (
    <form ref={formRef} className="login agree" noValidate onSubmit={submit}>
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1} aria-describedby="agree-note">약관 동의</h1>
      <p id="agree-note" className="sub">처음 오셨습니다. 필수 {REQUIRED.length}개에 동의하면 로그인이 끝납니다. {note}</p>
      <label className="check check-all">
        <input type="checkbox" checked={missing.length === 0} onChange={toggleRequired} />
        <span><b>필수 {REQUIRED.length}개 모두 동의</b></span>
      </label>
      <h2>필수</h2>
      <ul role="list">{REQUIRED.map(row)}</ul>
      <h2>선택</h2>
      <p className="hint">동의하지 않아도 모든 기능을 쓸 수 있습니다.</p>
      <ul role="list">{OPTIONAL.map(row)}</ul>
      {problem && <p role="alert" className="form-error">{problem}</p>}
      <div className="agree-end"><button type="submit" className="button primary">동의하고 시작하기</button></div>
      <Link to={from} replace className="login-skip">로그인하지 않고 계속 보기</Link>
    </form>
  )
}
