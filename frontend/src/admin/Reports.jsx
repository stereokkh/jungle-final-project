import { useState } from 'react'
import { announce } from '../a11y/announce'
import { useAction, useLoad } from './api.js'
import { CAPTIONS, STATUS, TRACK, failedOf, longTime, shortTime } from './format.js'
import Retry from './Retry.jsx'
import { Badge, Button, Chips, Failure, Head, Pager, Rows, useFilter } from './ui.jsx'

const RETRY = { convert: '영상 다시 변환', description: '해설 다시 처리', captions: '자막 다시 처리' }

function Detail({ report, action, onRetry }) {
  const { video, detail, reason, created_at, closed_at } = report
  const failed = failedOf(video)
  const close = [`/admin/reports/${report.id}/close`]
  const url = `/admin/videos/${encodeURIComponent(video.video_id)}`
  const facts = [
    ['영상', `${video.title} · ${video.channel}`],
    ['신고 내용', detail ? `“${detail}”` : '적은 내용이 없습니다.'],
    ['신고 시각', longTime(created_at)],
    ['지금 상태', `영상 ${STATUS[video.status].name} · 화면 해설 ${TRACK(video).name} · 자막 ${CAPTIONS(video).name}`],
    ...(closed_at ? [['처리한 시각', longTime(closed_at)]] : []),
  ]
  return (
    <section className="card detail" aria-labelledby="report">
      <h2 id="report">{reason}</h2>
      <dl>{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <Failure error={action.error} />
      {!closed_at && (
        <>
          {(failed || video.status === 'published') && (
            <div className="actions start">
              {failed && <Button look="primary" onClick={onRetry}>{RETRY[failed]}</Button>}
              {video.status === 'published' && <Button look="danger" onClick={() => action.run([[`${url}/hide`], close], '공개를 멈추고 신고를 끝냈습니다.')}>공개 중지</Button>}
            </div>
          )}
          <div className="actions start"><Button onClick={() => action.run([close], '신고를 끝냈습니다.')}>조치 없이 끝내기</Button></div>
        </>
      )}
    </section>
  )
}

export default function Reports() {
  const [filter, set, query] = useFilter({ state: 'all' })
  const { data, error, reload } = useLoad(`/admin/reports?${query}`)
  const action = useAction(reload)
  const [picked, setPicked] = useState(null)
  const [retrying, setRetrying] = useState(false)
  const report = data?.items.find(({ id }) => id === picked) ?? data?.items[0]
  const columns = [
    {
      name: '신고 이유 · 영상',
      show: (r) => (
        <button type="button" className="name pick" aria-pressed={r === report} onClick={() => { setPicked(r.id); announce(`${r.reason}. 자세한 내용을 열었습니다.`) }}>
          <b>{r.reason}</b><small>{r.video.title}</small>
        </button>
      ),
    },
    { name: '신고 시각', width: 106, show: (r) => shortTime(r.created_at) },
    { name: '상태', width: 100, show: (r) => <Badge tone={r.closed_at ? 'good' : 'fail'}>{r.closed_at ? '처리 끝' : '새 신고'}</Badge> },
  ]
  return (
    <>
      <Head title="신고 관리">시청자가 보낸 신고를 확인하고 처리합니다.</Head>
      <Failure error={error} reload={reload} />
      <div className="filters">
        <Chips label="신고 상태" value={filter.state} choices={[['all', '전체', data?.counts.all], ['new', '새 신고', data?.counts.new], ['closed', '처리 끝', data?.counts.closed]]} onChange={(state) => set({ state })} />
      </div>
      {data && !report && <p className="card empty">신고가 없습니다.</p>}
      {report && (
        <div className="split">
          <div className="tall"><Rows label="신고" columns={columns} rows={data.items} keyOf={(r) => r.id} selected={report.id} /></div>
          <Detail report={report} action={action} onRetry={() => setRetrying(true)} />
        </div>
      )}
      {data && <Pager page={filter.page} next={data.next_page} onChange={(page) => set({ page })} />}
      {retrying && <Retry video={report.video} type={failedOf(report.video)} after={[[`/admin/reports/${report.id}/close`]]} reload={reload} onClose={() => setRetrying(false)} />}
    </>
  )
}
