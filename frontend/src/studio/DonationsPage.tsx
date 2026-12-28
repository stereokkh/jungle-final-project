import { useState } from 'react'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { StudioTitle } from './Parts'
import { DONATIONS, won } from './sample'

const PERIODS = [['week', '7일', 7], ['month', '30일', 30], ['all', '전체', Infinity]] as const
const DAY: Record<string, number> = { '12월 26일': 2, '12월 22일': 6, '12월 19일': 9, '12월 15일': 13, '12월 8일': 20 } // 예시 자료의 며칠 전

// 후원 내역(Figma v0.7). 기간을 고르면 합계와 목록이 함께 바뀐다. 표는 좁은 화면에서 줄마다 카드처럼 보인다
export default function DonationsPage() {
  const titleRef = usePage('후원 내역')
  const [period, setPeriod] = useState<(typeof PERIODS)[number][0]>('month')
  const days = PERIODS.find(([value]) => value === period)![2]
  const list = DONATIONS.filter((donation) => (DAY[donation.date] ?? 0) <= days)
  const total = list.reduce((sum, donation) => sum + donation.amount, 0)
  const people = new Set(list.map((donation) => donation.name)).size
  return (
    <div className="studio-page">
      <StudioTitle title="후원 내역" titleRef={titleRef} />
      <div className="studio-filter" role="group" aria-label="기간">
        {PERIODS.map(([value, label]) => (
          <button key={value} type="button" className="chip" aria-pressed={period === value} onClick={() => setPeriod(value)}>
            {period === value && <Icon name="check" />}{label}
          </button>
        ))}
      </div>
      <dl className="stats summary" aria-live="polite">
        <div><dt>받은 금액</dt><dd>{won(total)}</dd></div>
        <div><dt>후원</dt><dd>{list.length}건</dd></div>
        <div><dt>보낸 사람</dt><dd>{people}명</dd></div>
      </dl>
      <section className="panel" aria-labelledby="donation-list-title">
        <h2 id="donation-list-title">받은 후원</h2>
        {list.length === 0 ? <p className="hint">이 기간에 받은 후원이 없습니다.</p> : (
          <table className="data-table">
            <thead><tr><th scope="col">날짜</th><th scope="col">보낸 사람</th><th scope="col">금액</th><th scope="col">메시지</th><th scope="col">어디서</th></tr></thead>
            <tbody>
              {list.map((donation) => (
                <tr key={donation.id}>
                  <td data-label="날짜">{donation.date} {donation.time}</td>
                  <th scope="row" data-label="보낸 사람">{donation.name}</th>
                  <td data-label="금액" className="money">{won(donation.amount)}</td>
                  <td data-label="메시지">{donation.message || <span className="hint">메시지 없음</span>}</td>
                  <td data-label="어디서">{donation.where}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
