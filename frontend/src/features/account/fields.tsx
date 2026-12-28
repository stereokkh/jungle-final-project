import type { InputHTMLAttributes, Ref } from 'react'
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

// SNS 로그인과 이메일 회원가입이 같이 쓰는 약관 동의 목록. 이름은 agreed, 값은 약관 id다(docs/interfaces/login.md).
export function TermsList({ error }: { error?: string }) {
  return (
    <ul role="list" className="terms">
      {TERMS.map(({ id, name, short, required, details }) => (
        <li key={id}>
          <label>
            <input type="checkbox" name="agreed" value={id} required={required} aria-describedby={`term-${id}`} aria-invalid={error && required ? true : undefined} />
            <span>{name} ({required ? '필수' : '선택'})</span>
          </label>
          <p id={`term-${id}`} className="hint">{short}</p>
          {details.length > 0 && (
            <details>
              <summary>{name} 자세히 보기</summary>
              <dl>{details.map((item) => <div key={item.name}><dt>{item.name}</dt><dd>{item.text}</dd></div>)}</dl>
            </details>
          )}
        </li>
      ))}
    </ul>
  )
}
