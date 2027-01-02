import type { InputHTMLAttributes, Ref } from 'react'
import { Link } from 'react-router'
import { ABOUT_PAGES } from '../../data/about'
import { TERMS } from '../../data/terms'

// 이름표, 미리 보는 안내, 오류가 붙은 입력 칸. 오류는 칸 바로 아래에 글로 보이고, 칸이 그 글을 함께 읽는다(aria-describedby).
// 오류가 생기면 aria-invalid로 틀린 칸이라고 알린다. 첫 오류 칸으로 초점을 옮기는 일은 폼이 한다.
export function Field({ id, label, hint, error, ref, ...input }: { id: string; label: string; hint?: string; error?: string; ref?: Ref<HTMLInputElement> } & InputHTMLAttributes<HTMLInputElement>) {
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && <p id={`${id}-hint`} className="hint">{hint}</p>}
      <input ref={ref} id={id} name={id} aria-invalid={error ? true : undefined} aria-describedby={described} {...input} />
      {error && <p id={`${id}-error`} className="field-error">{error}</p>}
    </div>
  )
}

// 약관 전문. 적던 것이 지워지지 않게 새 창으로 연다
export const TermPage = ({ page }: { page: string }) => <p><Link to={`/about/${page}`} target="_blank" className="text-link">{ABOUT_PAGES[page].name} 전문 보기<span className="sr-only"> (새 창)</span></Link></p>

// 아이디 회원가입에서 보여 주는 약관 동의 목록. 이름은 agreed, 값은 약관 id다(docs/interfaces/login.md).
export function TermsList({ error }: { error?: string }) {
  return (
    <ul role="list" className="terms">
      {TERMS.map(({ id, name, short, required, details, page }) => (
        <li key={id} className="term">
          <label className="check">
            <input type="checkbox" name="agreed" value={id} required={required} aria-describedby={`term-${id}`} aria-invalid={error && required ? true : undefined} />
            <span><b>{name}</b> <em>{required ? '필수' : '선택'}</em></span>
          </label>
          <p id={`term-${id}`}>{short}</p>
          {details.length > 0 && (
            <details>
              <summary>{name} 자세히 보기</summary>
              <dl>{details.map((item) => <div key={item.name}><dt>{item.name}</dt><dd>{item.text}</dd></div>)}</dl>
              {page && <TermPage page={page} />}
            </details>
          )}
        </li>
      ))}
    </ul>
  )
}
