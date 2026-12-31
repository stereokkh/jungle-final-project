import { Link } from 'react-router'
import { useAdmin, useLoad } from './api.js'
import { FEATURES, costOf, longDay, longTime, number, shortTime, usd } from './format.js'
import { Failure, Head, Name, Rows, Stat, StatusBadge, TrackBadge } from './ui.jsx'

const RECENT = [
  { name: '최근 올라온 영상', show: (v) => <Name title={v.title} sub={v.channel} /> },
  { name: '영상 상태', width: 136, show: (v) => <StatusBadge video={v} /> },
  { name: '화면 해설', width: 136, show: (v) => <TrackBadge video={v} track="description" /> },
  { name: '자막', width: 136, show: (v) => <TrackBadge video={v} track="captions" /> },
  { name: '올린 시각', width: 144, show: (v) => shortTime(v.created_at) },
]

function Todo({ title, to, button, children }) {
  return (
    <li>
      <Name title={title} sub={children} />
      <Link to={to} className="btn line">{button}</Link>
    </li>
  )
}

export default function Home() {
  const { overview, overviewError, refresh } = useAdmin()
  const title = '대시보드'
  if (!overview) return <><Head title={title}>{!overviewError && '불러오는 중입니다.'}</Head><Failure error={overviewError} reload={refresh} /></>
  return <Loaded overview={overview} title={title} />
}

function Loaded({ overview, title }) {
  const { failed, processing, queued, new_reports, last_report_at, unpriced_titles, recent, month_start, now } = overview
  const { data, error, reload } = useLoad(`/admin/costs?size=1&since=${encodeURIComponent(month_start)}`)
  const total = data?.total
  const callsOf = (...parts) => parts.reduce((sum, part) => sum + (costOf(data.parts, part)?.calls ?? 0), 0)
  const kinds = [['변환', failed.convert], ['해설', failed.description], ['자막', failed.captions]].filter(([, n]) => n)
  const nothing = !failed.videos && !new_reports && !total?.unpriced_calls
  return (
    <>
      <Head title={title}>{longDay(month_start)}부터 {longDay(now)}까지의 기록입니다. 마지막 갱신 {longTime(now)}</Head>
      <Failure error={error} reload={reload} />
      <div className="stats">
        <Stat name="이번 달 AI 비용" value={total ? usd(total.cost_usd ?? 0) : '—'}>{total && (total.unpriced_calls ? `금액 미확정 호출 ${number(total.unpriced_calls)}건은 빠져 있습니다` : '금액을 모르는 호출이 없습니다')}</Stat>
        <Stat name="이번 달 AI 호출" value={total ? `${number(total.calls)}건` : '—'}>{total && `영상 ${number(callsOf('description', 'sound'))}건 · 음성과 검색 ${number(callsOf('voice', 'search'))}건`}</Stat>
        <Stat name="처리 중이거나 기다리는 영상" value={`${number(processing + queued)}개`}>처리 중 {number(processing)}개 · 대기 {number(queued)}개</Stat>
        <Stat name="처리에 실패한 영상" value={`${number(failed.videos)}개`} bad={failed.videos > 0}>{kinds.map(([name, n]) => `${name} ${number(n)}개`).join(' · ') || '실패한 영상이 없습니다'}</Stat>
      </div>
      <div className="halves">
        <section className="card" aria-labelledby="todo">
          <h2 id="todo">확인이 필요한 일</h2>
          {nothing ? <p className="quiet">지금 확인할 일이 없습니다.</p> : (
            <ul className="todo" role="list">
              {failed.videos > 0 && <Todo title={`처리에 실패한 영상 ${number(failed.videos)}개`} to="/work?work=failed" button="처리 현황 보기">{failed.titles.join(', ')}</Todo>}
              {new_reports > 0 && <Todo title={`새 신고 ${number(new_reports)}건`} to="/reports" button="신고 보기">가장 최근 신고 {longTime(last_report_at)}</Todo>}
              {total?.unpriced_calls > 0 && <Todo title={`금액이 정해지지 않은 호출 ${number(total.unpriced_calls)}건`} to="/costs" button="비용 보기">단가표에 없는 모델입니다. {unpriced_titles.join(', ')}</Todo>}
            </ul>
          )}
        </section>
        <section className="card" aria-labelledby="features">
          <h2 id="features">기능별 AI 비용</h2>
          <ul className="bars-list" role="list">
            {Object.entries(FEATURES).map(([part, name]) => {
              const cost = Number((data && costOf(data.parts, part)?.cost_usd) ?? 0)
              const share = cost / (Number(total?.cost_usd) || 1)
              return (
                <li key={part}>
                  <span>{name}</span><b>{data ? `${usd(cost)} · ${Math.round(share * 100)}%` : '—'}</b>
                  <div aria-hidden="true"><i style={{ width: `${share * 100}%`, minWidth: cost && 6 }} /></div>
                </li>
              )
            })}
          </ul>
        </section>
      </div>
      <Rows label="최근 올라온 영상" columns={RECENT} rows={recent} keyOf={(v) => v.video_id} empty="아직 영상이 없습니다." />
    </>
  )
}
