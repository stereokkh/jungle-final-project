import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { useLoad } from './api.js'
import { CAPTIONS, FEATURES, STATUS, TRACK, costOf, failedOf, lengthOf, longDay, number, perTenMinutes, shortTime, usd } from './format.js'
import { spokenTime } from '../data/format'
import Retry from './Retry.jsx'
import { Badge, Button, Chips, Failure, Head, Name, Pager, Rows, Select, Stat, useFilter } from './ui.jsx'

const DAY = 86_400_000
// 고른 기간의 시작. 한국은 서머타임이 없어서 늘 UTC보다 9시간 빨라요.
function periods() {
  const now = Date.now()
  const here = new Date(now + 9 * 3_600_000)
  const month = Date.UTC(here.getUTCFullYear(), here.getUTCMonth(), 1) - 9 * 3_600_000
  const range = (since) => `${longDay(since)} ~ ${longDay(now)}`
  return {
    month: [range(month), month],
    week: [`최근 7일 (${range(now - 7 * DAY)})`, now - 7 * DAY],
    days: [`최근 30일 (${range(now - 30 * DAY)})`, now - 30 * DAY],
    all: ['처음부터 모두', null],
  }
}

// 금액이 없으면 왜 없는지 적어요.
function PartCost({ video, part }) {
  const cost = costOf(video.parts, part)
  const { name, tone } = (part === 'sound' ? CAPTIONS : TRACK)(video)
  if (tone === 'fail') return <span className="bad">실패</span>
  if (cost) return usd(cost.cost_usd)
  return <span className="quiet">{{ busy: '처리 중', wait: '대기' }[tone] ?? (name === '완료' ? '—' : '작업 없음')}</span>
}
const Unpriced = ({ count }) => (count ? <Badge tone="warn">{number(count)}건</Badge> : <span className="quiet">없음</span>)

const COLUMNS = [
  { name: '영상', show: (v) => <Name title={v.title ? <Link to={`/costs/${encodeURIComponent(v.video_id)}`}>{v.title}</Link> : '지운 영상'} sub={v.video_id} /> },
  { name: '길이', width: 80, right: true, show: (v) => (v.duration_ms ? lengthOf(v) : '—') },
  { name: '화면 해설', width: 100, right: true, show: (v) => <PartCost video={v} part="description" /> },
  { name: '소리 자막', width: 100, right: true, show: (v) => <PartCost video={v} part="sound" /> },
  { name: '합계', width: 92, right: true, show: (v) => <b>{usd(v.cost_usd)}</b> },
  { name: '10분당', width: 92, right: true, show: (v) => usd(perTenMinutes(v)) },
  { name: 'AI 호출', width: 76, right: true, show: (v) => `${number(v.calls)}건` },
  { name: '금액 미확정', width: 104, right: true, show: (v) => <Unpriced count={v.unpriced_calls} /> },
]

export function Costs() {
  const [choices] = useState(periods)
  const [period, setPeriod] = useState('month')
  const [filter, set, query] = useFilter({ latest: 'true' })
  const since = choices[period][1]
  if (since) query.set('since', new Date(since).toISOString())
  const { data, error, reload } = useLoad(`/admin/costs?${query}`)
  const part = (name) => data && costOf(data.parts, name)
  const calls = (name) => `호출 ${number(part(name)?.calls ?? 0)}건 · 영상과 무관`
  const money = (sum) => (data ? usd(sum?.cost_usd ?? 0) : '—')
  const ten = data?.ten_minutes
  return (
    <>
      <Head title="AI 비용" actions={<Select label="기간" value={period} choices={Object.entries(choices).map(([key, [name]]) => [key, name])} onChange={(value) => { setPeriod(value); set({}) }} />}>
        영상별·기능별로 AI를 부른 비용을 모아 보여 줍니다. 금액은 미국 달러이며, AWS 서버 비용은 들어 있지 않습니다.
      </Head>
      <Failure error={error} reload={reload} />
      <div className="stats">
        <Stat name="전체 합계" value={money(data?.total)}>호출 {number(data?.total.calls ?? 0)}건</Stat>
        <Stat name="화면 해설" value={money(part('description'))}>해설 문장과 해설 음성</Stat>
        <Stat name="소리 자막" value={money(part('sound'))}>소리 구분과 대사 받아쓰기</Stat>
        <Stat name="음성 명령" value={money(part('voice'))}>{calls('voice')}</Stat>
        <Stat name="검색" value={money(part('search'))}>{calls('search')}</Stat>
      </div>
      <section className="card ten" aria-labelledby="ten">
        <div>
          <h2 id="ten">10분 영상 한 개를 처리하는 비용</h2>
          <p>{!ten ? '불러오는 중입니다.' : ten.videos ? `처리가 끝난 영상 ${number(ten.videos)}개를 길이로 나눠 계산했습니다. 영상마다 가장 최근 처리만 셉니다.` : '이 기간에 비용을 기록한 영상 가운데 해설과 자막이 모두 끝난 것이 아직 없습니다.'}</p>
        </div>
        <dl>
          <div><dt>화면 해설</dt><dd>{ten?.videos ? usd(ten.description ?? 0) : '—'}</dd></div>
          <div><dt>소리 자막</dt><dd>{ten?.videos ? usd(ten.sound ?? 0) : '—'}</dd></div>
          <div><dt>합계</dt><dd className="accent">{ten?.videos ? usd(Number(ten.description ?? 0) + Number(ten.sound ?? 0)) : '—'}</dd></div>
        </dl>
      </section>
      <div className="filters">
        <Chips label="집계 기준" value={filter.latest} choices={[['true', '최근 처리만'], ['false', '다시 처리한 기록까지 모두']]} onChange={(latest) => set({ latest })} />
        {data && <p className="quiet end">{number(data.video_count)}개 영상</p>}
      </div>
      {data && (
        <>
          <Rows
            label="영상별 AI 비용" columns={COLUMNS} rows={data.items} keyOf={(v) => v.video_id} empty="이 기간에는 영상을 처리한 AI 비용이 없습니다."
            foot={['영상 합계', '', usd(costOf(data.video_parts, 'description')?.cost_usd ?? 0), usd(costOf(data.video_parts, 'sound')?.cost_usd ?? 0), usd(data.video_total.cost_usd ?? 0), '', `${number(data.video_total.calls)}건`, data.video_total.unpriced_calls ? `${number(data.video_total.unpriced_calls)}건` : '없음']}
          />
          <Pager page={filter.page} next={data.next_page} onChange={(page) => set({ page })} />
        </>
      )}
      <p className="note">금액 미확정은 호출은 성공했지만 단가가 정해지지 않은 기록입니다. 이런 기록이 있는 영상은 실제 비용이 더 클 수 있습니다.</p>
    </>
  )
}

// 기록에는 한 일의 이름이 없어서 기능과 세는 단위로 알아내요.
function workOf({ part, unit, provider }) {
  if (part === 'description') return unit === 'token' ? '해설 문장 만들기' : '해설 음성 만들기'
  if (part === 'sound') return unit === 'token' ? '자막 만들기' : provider === 'self' ? '소리 구분' : '대사 받아쓰기'
  return FEATURES[part]
}
function usageOf({ unit, input_amount: input, output_amount: output }) {
  if (input === null) return <span className="quiet">알 수 없음</span>
  if (unit === 'audio_ms') return `소리 ${spokenTime(Math.round(input / 1000))}`
  if (unit === 'char') return `${number(input)}자`
  return `입력 ${number(input)}${output === null ? '' : ` · 출력 ${number(output)}`} 토큰`
}
const CALLS = [
  { name: '시각', width: 150, show: (c) => shortTime(c.created_at) },
  { name: '기능', width: 106, show: (c) => FEATURES[c.part] },
  { name: '한 일', show: (c) => c.work },
  { name: 'AI 서비스 · 모델', width: 226, show: (c) => `${c.provider} · ${c.model}` },
  { name: '사용량', width: 206, show: (c) => usageOf(c) },
  { name: '금액', width: 92, right: true, show: (c) => <b>{usd(c.cost_usd)}</b> },
  { name: '결과', width: 108, indent: true, show: (c) => <Badge tone={c.ok ? 'good' : 'fail'}>{c.ok ? '성공' : '실패'}</Badge> },
]

export function VideoCosts() {
  const { id } = useParams()
  const { data, error, reload } = useLoad(`/admin/costs/${encodeURIComponent(id)}`)
  const [retrying, setRetrying] = useState(false)
  const back = <Link to="/costs" className="back">← AI 비용으로</Link>
  if (!data) return <>{back}<Head title="영상별 비용">{!error && '불러오는 중입니다.'}</Head><Failure error={error} reload={reload} /></>

  const failed = failedOf(data)
  const failures = new Set() // 앞에서 실패한 일을 또 했으면 "다시 만들기"로 적어요
  const calls = data.items.map((call) => {
    const work = workOf(call)
    const again = failures.has(work)
    if (!call.ok) failures.add(work)
    return { ...call, work: again ? work.replace(/ 만들기$/, ' 다시 만들기') : work }
  })
  const parts = data.parts.map((p) => `${FEATURES[p.part]} ${usd(p.cost_usd)}`).join(' · ')
  const ten = perTenMinutes(data)
  return (
    <>
      {back}
      <Head title={data.title} actions={<>
        {data.status === 'published' && <a className="btn plain" href={`./#/watch/${encodeURIComponent(id)}`}>시청 화면 열기</a>}
        {failed && <Button look="line" onClick={() => setRetrying(true)}>다시 처리</Button>}
      </>}>{data.channel} · {lengthOf(data)} · {id} · {data.status === 'published' ? '공개됨' : STATUS[data.status].name}</Head>
      <Failure error={error} reload={reload} />
      <div className="stats">
        <Stat name="AI 비용 합계" value={usd(data.cost_usd ?? (data.calls ? null : 0))}>{parts || 'AI를 부른 기록이 없습니다'}</Stat>
        <Stat name="AI 호출" value={`${number(data.calls)}건`}>성공 {number(data.calls - data.failed_calls)}건 · 실패 {number(data.failed_calls)}건</Stat>
        <Stat name="조회수" value={`${number(data.view_count)}회`}>공개한 뒤 늘어난 AI 호출 {number(data.calls_after_publish)}건</Stat>
        <Stat name="10분당 비용" value={usd(ten)}>{ten === null ? '해설과 자막이 모두 끝나면 나옵니다' : '영상 길이로 환산한 값'}</Stat>
      </div>
      <p className="tip">한 번 만든 해설과 자막을 저장해 두고 모든 시청자에게 보여 줍니다. 조회수가 늘어도 AI 호출은 늘지 않아야 합니다.</p>
      <Rows label="AI 호출 기록" columns={CALLS} rows={calls.map((call, i) => ({ ...call, i }))} keyOf={(c) => c.i} empty="이 영상을 처리하며 AI를 부른 기록이 없습니다." />
      {data.calls > calls.length && <p className="note">오래된 것부터 {number(calls.length)}건만 보여 줍니다.</p>}
      <p className="note">AI에 보낸 글과 받은 글, 이용자의 음성과 검색어는 기록하지 않습니다.</p>
      {retrying && <Retry video={data} type={failed} reload={reload} onClose={() => setRetrying(false)} />}
    </>
  )
}
