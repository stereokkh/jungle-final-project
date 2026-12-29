import { useState, type FormEvent, type ReactNode } from 'react'
import Modal from '../../a11y/Modal'

// 결제는 연결하지 않았다. 후원한 것처럼 채팅에만 보인다.
export default function DonateDialog({ channel, onClose, onDonate, frame = (form) => form }: {
  channel: string
  onClose: () => void
  onDonate: (amount: number, text: string) => void
  frame?: (form: ReactNode, close: () => void) => ReactNode // 창 안에서 후원 칸을 감싼다(충전 탭)
}) {
  const [amount, setAmount] = useState(5000)
  return (
    <Modal title="후원하기" onClose={onClose}>
      {(close) => frame(
        <form
          onSubmit={(event: FormEvent<HTMLFormElement>) => {
            event.preventDefault()
            const text = String(new FormData(event.currentTarget).get('message')).trim()
            close()
            onDonate(amount, text || '응원합니다')
          }}
        >
          <p>{channel}에 후원합니다.</p>
          <div className="amounts" role="group" aria-label="금액">
            {[1000, 5000, 10000].map((value) => (
              <button key={value} type="button" aria-pressed={value === amount} onClick={() => setAmount(value)}>{value.toLocaleString('ko-KR')}원</button>
            ))}
          </div>
          <div className="write"><input name="message" aria-label="함께 보낼 말" placeholder="함께 보낼 말" autoComplete="off" /></div>
          <div className="row">
            <button type="submit" className="button primary">{amount.toLocaleString('ko-KR')}원 후원</button>
            <button type="button" className="button" onClick={close}>취소</button>
          </div>
          <p className="hint">아직 결제를 연결하지 않아 실제로 돈이 나가지 않습니다.</p>
        </form>, close,
      )}
    </Modal>
  )
}
