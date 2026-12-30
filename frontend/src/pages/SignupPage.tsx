import { useRef, useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import { ApiError, failureText } from '../data/api'
import { startSession } from '../data/session'
import { TERMS } from '../data/terms'
import { useViewer } from '../data/ViewerProvider'
import { createAccount } from '../features/account/idAccount'
import { Field, TermsList } from '../features/account/fields'

// 아이디 회원가입(#248). 받는 것은 아이디, 비밀번호, 닉네임뿐이다. 이름과 전화번호는 받지 않는다.
// 약관은 SNS 로그인과 같은 것을 같은 자리에서 받는다(data/terms.ts).
const ACCOUNT_RULE = '영문과 숫자로 4자에서 20자까지입니다.'
const PASSWORD_RULE = '8자 이상 넣어 주세요. 비밀번호 찾기가 아직 없으니 잊지 않게 적어 두세요.'
const NICKNAME_RULE = '2자에서 12자까지, 댓글과 채널에 보이는 이름입니다.'
const ACCOUNT_SHAPE = /^[A-Za-z0-9]{4,20}$/

type Errors = Partial<Record<'account' | 'password' | 'confirm' | 'nickname' | 'terms', string>>

function check(form: FormData): Errors {
  const account = String(form.get('account')).trim()
  const password = String(form.get('password'))
  const confirm = String(form.get('confirm'))
  const nickname = String(form.get('nickname')).trim()
  const agreed = form.getAll('agreed')
  const errors: Errors = {}
  if (!account) errors.account = '아이디를 입력해 주세요.'
  else if (!ACCOUNT_SHAPE.test(account)) errors.account = `아이디 규칙에 맞지 않습니다. ${ACCOUNT_RULE}`
  if (!password) errors.password = '비밀번호를 입력해 주세요.'
  else if (password.length < 8) errors.password = '비밀번호가 짧습니다. 8자 이상 넣어 주세요.'
  if (!confirm) errors.confirm = '비밀번호를 한 번 더 입력해 주세요.'
  else if (confirm !== password) errors.confirm = '위에 입력한 비밀번호와 다릅니다.'
  if (nickname.length < 2 || nickname.length > 12) errors.nickname = `닉네임은 ${NICKNAME_RULE.split(',')[0]}입니다.`
  const missing = TERMS.filter(({ required, id }) => required && !agreed.includes(id))
  if (missing.length > 0) errors.terms = `필수 항목에 동의해 주세요: ${missing.map(({ name }) => name).join(', ')}`
  return errors
}

export default function SignupPage() {
  const titleRef = usePage('회원가입')
  const navigate = useNavigate()
  const { state } = useLocation()
  const from: string = state?.from ?? '/'
  const { toast } = useApp()
  const [already] = useState(useViewer().signedIn)
  const [errors, setErrors] = useState<Errors>({})
  const [problem, setProblem] = useState('')
  const [sending, setSending] = useState(false)
  const formRef = useRef<HTMLFormElement>(null)

  // 오류가 있으면 첫 오류 칸으로 초점을 옮긴다. 칸이 자기 오류 글을 함께 읽는다.
  function showErrors(next: Errors) {
    setErrors(next)
    const count = Object.keys(next).length
    announce(`입력한 내용 ${count}곳을 확인해 주세요.`)
    requestAnimationFrame(() => {
      const first = next.terms && Object.keys(next).length === 1
        ? formRef.current?.querySelector<HTMLInputElement>('input[name="agreed"]:required:not(:checked)')
        : formRef.current?.querySelector<HTMLInputElement>('input[aria-invalid="true"]')
      first?.focus()
    })
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (sending) return
    const form = new FormData(event.currentTarget)
    const found = check(form)
    setProblem('')
    if (Object.keys(found).length > 0) return showErrors(found)
    setErrors({})
    setSending(true)
    try {
      const session = await createAccount({
        account: String(form.get('account')),
        password: String(form.get('password')),
        name: String(form.get('nickname')).trim(),
        agreed: form.getAll('agreed') as string[],
      })
      startSession(session, true)
      toast(`회원가입을 마쳤습니다. ${session.name}님, 환영합니다.`)
      navigate(from, { replace: true })
    } catch (error) {
      setSending(false)
      const status = error instanceof ApiError ? error.status : 0
      if (status === 409) return showErrors({ account: '이미 있거나 쓸 수 없는 아이디입니다. 다른 아이디를 넣어 주세요.' })
      setProblem(failureText(error))
    }
  }

  // 입력을 고치면 그 칸의 오류를 지운다. 다시 보낼 때 다시 확인한다.
  const clear = (name: keyof Errors) => () => { if (errors[name]) setErrors(({ [name]: _, ...rest }) => rest) }

  if (already) return <Navigate to="/" replace />
  const count = Object.keys(errors).length
  return (
    <form ref={formRef} className="login signup agree" noValidate onSubmit={submit}>
      <p className="logo" aria-hidden="true">Audivia</p>
      <h1 ref={titleRef} tabIndex={-1}>회원가입</h1>
      <p className="sub">아이디로 계정을 만듭니다.</p>
      {count > 0 && <p className="box field-summary">입력한 내용 {count}곳을 확인해 주세요.</p>}
      {problem && <p role="alert" className="box">{problem}</p>}

      <Field id="account" label="아이디" autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={20} hint={ACCOUNT_RULE} error={errors.account} onChange={clear('account')} />
      <Field id="password" label="비밀번호" type="password" autoComplete="new-password" maxLength={100} hint={PASSWORD_RULE} error={errors.password} onChange={clear('password')} />
      <Field id="confirm" label="비밀번호 확인" type="password" autoComplete="new-password" error={errors.confirm} onChange={clear('confirm')} />
      <Field id="nickname" label="닉네임" autoComplete="nickname" maxLength={12} hint={NICKNAME_RULE} error={errors.nickname} onChange={clear('nickname')} />

      <fieldset className="terms-box" aria-describedby={errors.terms ? 'terms-error' : undefined} onChange={clear('terms')}>
        <legend>약관 동의</legend>
        <TermsList error={errors.terms} />
        {errors.terms && <p id="terms-error" className="field-error">{errors.terms}</p>}
      </fieldset>

      <button type="submit" className="button primary" aria-disabled={sending || undefined}>{sending ? '가입하는 중' : '동의하고 가입하기'}</button>
      <p className="login-more">이미 계정이 있나요? <Link to="/login" state={{ from }} className="login-skip">로그인으로</Link></p>
    </form>
  )
}
