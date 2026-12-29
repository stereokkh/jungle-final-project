import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react'
import { won } from '../../data/donation'

const TABS = [{ id: 'donate', name: '후원' }, { id: 'charge', name: '충전' }] as const
export type DonateTab = typeof TABS[number]['id']
const AMOUNTS = [10_000, 50_000, 100_000]

// 후원 창 안의 [후원]과 [충전] 탭. 좌우 화살표로 옮기고, Tab은 고른 탭에만 멈춘다.
// 충전하고 돌아와도 쓰던 금액과 말이 남도록 후원 칸(children)은 지우지 않고 숨긴다.
export default function DonateTabs({ first, balance, onCharge, close, children }: {
  first: DonateTab
  balance: number | null
  onCharge: (amount: number) => Promise<string> // 결과를 알리는 말을 돌려준다
  close: () => void
  children: ReactNode
}) {
  const [tab, setTab] = useState<DonateTab>(first)
  const [amount, setAmount] = useState(AMOUNTS[0])
  const [result, setResult] = useState('')
  const [charging, setCharging] = useState(false)
  const tabsRef = useRef<HTMLDivElement>(null)

  // 창은 맨 앞의 것에 초점을 둔다. [충전]부터 열었으면 그 탭으로 옮긴다.
  useEffect(() => {
    if (first !== 'charge') return
    const timer = setTimeout(() => document.getElementById('tab-charge')?.focus())
    return () => clearTimeout(timer)
  }, [first])

  function move(event: KeyboardEvent) {
    const at = TABS.findIndex(({ id }) => id === tab)
    const to = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: -1 }[event.key]
    if (to === undefined) return
    event.preventDefault()
    const next = (to + TABS.length) % TABS.length
    setTab(TABS[next].id)
    tabsRef.current!.querySelectorAll('button')[next].focus()
  }
  async function charge(event: FormEvent) {
    event.preventDefault()
    if (charging) return // 두 번 누르면 두 번 충전된다
    setResult('')
    setCharging(true)
    setResult(await onCharge(amount))
    setCharging(false)
  }
  return (
    <>
      <div ref={tabsRef} className="segments donate-tabs" role="tablist" aria-label="후원과 충전" onKeyDown={move}>
        {TABS.map(({ id, name }) => (
          <button key={id} id={`tab-${id}`} type="button" role="tab" aria-selected={id === tab} aria-controls={`panel-${id}`} tabIndex={id === tab ? 0 : -1} onClick={() => setTab(id)}>{name}</button>
        ))}
      </div>
      {balance !== null && <p>남은 포인트 <b>{balance.toLocaleString('ko-KR')}</b></p>}
      <div id="panel-donate" role="tabpanel" aria-labelledby="tab-donate" hidden={tab !== 'donate'}>{children}</div>
      <div id="panel-charge" role="tabpanel" aria-labelledby="tab-charge" hidden={tab !== 'charge'}>
        <form onSubmit={charge}>
          <div className="amounts" role="group" aria-label="충전할 금액">
            {AMOUNTS.map((value) => <button key={value} type="button" aria-pressed={value === amount} onClick={() => setAmount(value)}>{won(value)}</button>)}
          </div>
          {result && <p className="box">{result}</p>}
          <div className="row">
            <button type="submit" className="button primary" aria-disabled={charging || undefined}>{won(amount)} 충전</button>
            <button type="button" className="button" onClick={close}>닫기</button>
          </div>
          <p className="hint">시연용 가상 포인트입니다. 실제로 결제되지 않습니다.</p>
        </form>
      </div>
    </>
  )
}
