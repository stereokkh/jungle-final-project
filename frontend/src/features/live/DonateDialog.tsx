import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from 'react'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { amountOf, MOST, STEP, tierOf, won, wrongAmount } from '../../data/donation'

const QUICK = [1000, 5000, 10_000] // 원래 후원 창에 있던 금액 버튼(#234 리뷰)
import Avatar from '../../shared/Avatar'

export type DonateProps = {
  channel: string
  onClose: () => void
  onDonate: (amount: number, text: string) => void
}

// 기본 화면의 후원 창. 금액을 입력하거나 금액 버튼으로 고르고, 메시지를 쓴 뒤 [구매 후 보내기]를 누른다.
// 창을 열면 금액 입력란에 초점이 가고 숫자가 골라져 있어서 바로 고쳐 쓸 수 있다(#234 리뷰).
export default function DonateDialog({ channel, onClose, onDonate }: DonateProps) {
  const [typed, setTyped] = useState('5,000')
  const [text, setText] = useState('')
  const [wrong, setWrong] = useState('')
  const [paying, setPaying] = useState(false)
  const amountRef = useRef<HTMLInputElement>(null)
  const amount = amountOf(typed)
  // 창(showModal)이 초점을 옮긴 다음에 금액 입력란으로 옮기고 숫자를 골라 둔다
  useEffect(() => {
    if (paying) return
    const timer = setTimeout(() => { amountRef.current?.focus(); amountRef.current?.select() })
    return () => clearTimeout(timer)
  }, [paying])
  const tier = tierOf(amount)
  const message = text.trim().slice(0, tier.letters)

  function change(next: string) {
    setTyped(next)
    setWrong('')
  }
  function next(event: FormEvent) {
    event.preventDefault()
    const why = wrongAmount(amount)
    setWrong(why)
    if (why) return document.getElementById('donate-amount')?.focus()
    setPaying(true)
  }
  return (
    <Modal title={paying ? '결제' : `${channel}에 후원하기`} onClose={onClose}>
      {(close) => (paying ? (
        <PayScreen channel={channel} amount={amount} onBack={() => setPaying(false)} onPay={() => { close(); onDonate(amount, message) }} />
      ) : (
        <form className="donate-form" onSubmit={next} noValidate>
          <div className="donation" style={{ '--tier': tier.back, '--on-tier': tier.text } as CSSProperties}>
            <p><Avatar name="나" /><span><b>나</b><strong>{won(amount)}</strong></span></p>
            {message && <p>{message}</p>}
          </div>
          <label className="donate-amount">금액
            <input ref={amountRef} id="donate-amount" inputMode="numeric" autoComplete="off" value={typed} aria-invalid={wrong !== '' || undefined} aria-describedby="donate-wrong donate-note" onChange={(event) => change(event.target.value)} onBlur={() => { if (amount) setTyped(amount.toLocaleString('ko-KR')) }} />
            <span aria-hidden="true">원</span>
          </label>
          <p id="donate-wrong" role="alert" className="form-error">{wrong}</p>
          <div className="amounts" role="group" aria-label="금액 고르기">
            {QUICK.map((value) => (
              <button key={value} type="button" aria-pressed={amount === value} onClick={() => change(value.toLocaleString('ko-KR'))}>{won(value)}</button>
            ))}
          </div>
          <label className="donate-message">메시지(선택)
            <textarea rows={2} maxLength={tier.letters || undefined} disabled={tier.letters === 0} value={tier.letters === 0 ? '' : text} onChange={(event) => setText(event.target.value)} />
          </label>
          <p id="donate-note" className="hint">
            {tier.letters === 0 ? '2,000원부터 메시지를 쓸 수 있습니다. ' : `메시지는 ${tier.letters}자까지 쓸 수 있습니다. `}
            {tier.minutes > 0 ? `채팅 맨 위에 ${tier.minutes}분 동안 고정됩니다.` : '5,000원부터 채팅 맨 위에 고정됩니다.'}
          </p>
          <div className="row">
            <button type="button" className="button plain" onClick={close}>취소</button>
            <button type="submit" className="button primary">구매 후 보내기</button>
          </div>
        </form>
      ))}
    </Modal>
  )
}

// 시연용 결제 화면. 카드 번호 같은 결제 정보는 받지 않는다.
function PayScreen({ channel, amount, onBack, onPay }: { channel: string; amount: number; onBack: () => void; onPay: () => void }) {
  return (
    <div className="pay">
      <p className="box">시연용 화면입니다. 실제로 돈이 나가지 않습니다.</p>
      <dl>
        <div><dt>받는 채널</dt><dd>{channel}</dd></div>
        <div><dt>결제 수단</dt><dd>시연용 카드</dd></div>
        <div><dt>결제할 금액</dt><dd><b>{won(amount)}</b></dd></div>
      </dl>
      <div className="row">
        <button type="button" className="button plain" onClick={onBack}>뒤로</button>
        <button type="button" autoFocus className="button primary" onClick={onPay}>{won(amount)} 결제하기</button>
      </div>
    </div>
  )
}

const AMOUNTS = [1000, 3000, 5000, 10_000, 30_000, 50_000]
const TITLES = { amount: '1단계, 얼마를 보낼까요?', message: '2단계, 메시지를 쓸까요?', check: '3단계, 이대로 보낼까요?' }

// 시각 지원의 후원 창. 한 번에 하나만 묻는다: 금액, 메시지, 확인. 시간 제한이 없고, 마지막은 직접 눌러야 보낸다.
export function VisualDonateDialog({ channel, onClose, onDonate }: DonateProps) {
  const [step, setStep] = useState<keyof typeof TITLES>('amount')
  const [amount, setAmount] = useState(0)
  const [typed, setTyped] = useState('')
  const [wrong, setWrong] = useState('')
  const [text, setText] = useState('')
  const letters = tierOf(amount).letters

  function go(next: keyof typeof TITLES) {
    setStep(next)
    // 단계가 바뀌면 새 질문으로 초점을 옮겨 처음부터 읽게 한다
    setTimeout(() => document.getElementById('donate-step')?.focus())
  }
  function choose(value: number) {
    const why = wrongAmount(value)
    setWrong(why)
    if (why) return document.getElementById('donate-amount')?.focus()
    setAmount(value)
    go(tierOf(value).letters > 0 ? 'message' : 'check')
    setTimeout(() => announce(`${won(value)}을 골랐습니다.`), 100)
  }
  const message = text.trim().slice(0, letters)

  return (
    <Modal title="후원하기" onClose={onClose}>
      {(close) => (
        <div className="visual-donate">
          <h3 id="donate-step" tabIndex={-1}>{TITLES[step]}</h3>
          {step === 'amount' && (
            <>
              <div className="amounts">{AMOUNTS.map((value) => <button key={value} type="button" onClick={() => choose(value)}>{won(value)}</button>)}</div>
              <form className="write" noValidate onSubmit={(event) => { event.preventDefault(); choose(amountOf(typed)) }}>
                <input id="donate-amount" inputMode="numeric" autoComplete="off" aria-label="금액 직접 입력, 원" placeholder="직접 입력(원)" aria-invalid={wrong !== '' || undefined} aria-describedby="donate-wrong donate-note" value={typed} onChange={(event) => { setTyped(event.target.value); setWrong('') }} />
                <button type="submit" className="button primary">다음</button>
              </form>
              <p id="donate-wrong" role="alert" className="form-error">{wrong}</p>
              <p id="donate-note" className="hint">{won(STEP)} 단위로, 한 번에 {won(MOST)}까지 보낼 수 있습니다.</p>
              <button type="button" className="button" onClick={close}>취소</button>
            </>
          )}
          {step === 'message' && (
            <form onSubmit={(event) => { event.preventDefault(); go('check') }}>
              <label className="donate-message">함께 보낼 메시지, {letters}자까지
                <textarea rows={3} maxLength={letters} value={text} onChange={(event) => setText(event.target.value)} />
              </label>
              <div className="big-buttons two">
                <button type="button" className="big" onClick={() => { setText(''); go('check') }}>메시지 건너뛰기</button>
                <button type="submit" className="big primary">다음</button>
              </div>
              <button type="button" className="button" onClick={() => go('amount')}>금액 다시 고르기</button>
            </form>
          )}
          {step === 'check' && (
            <>
              <p className="donate-check"><b>{channel}</b>에 <b>{won(amount)}</b>을 보냅니다.</p>
              <p>{message ? `메시지: ${message}` : '메시지는 없습니다.'}</p>
              <p className="box">시연용 화면입니다. 실제로 돈이 나가지 않습니다.</p>
              <div className="big-buttons two">
                <button type="button" className="big" onClick={close}>취소</button>
                <button type="button" className="big primary" onClick={() => { close(); onDonate(amount, message) }}>{won(amount)} 보내기</button>
              </div>
              <button type="button" className="button" onClick={() => go('amount')}>금액 다시 고르기</button>
            </>
          )}
        </div>
      )}
    </Modal>
  )
}
