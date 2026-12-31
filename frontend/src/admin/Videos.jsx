import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { CATEGORIES } from '../data/broadcast'
import { useAction, useLoad } from './api.js'
import { STATUS, failedOf, lengthOf, number, shortTime } from './format.js'
import Retry from './Retry.jsx'
import { Button, Chips, Failure, Head, Name, Pager, Rows, Search, Select, StatusBadge, TrackBadge, useFilter } from './ui.jsx'

const WORKS = { all: '전체', failed: '실패', processing: '처리 중', queued: '대기', done: '완료', waiting: '작업 전' }
const none = <span className="quiet">—</span>

export function Work() {
  const [params] = useSearchParams() // 대시보드에서 오면 실패한 것부터 보여요
  const [filter, set, query] = useFilter({ work: params.get('work') in WORKS ? params.get('work') : 'all', sort: 'new' })
  const { data, error, reload } = useLoad(`/admin/videos?${query}`)
  const [retrying, setRetrying] = useState(null)
  const columns = [
    { name: '영상', show: (v) => <Name title={v.title} sub={`${v.channel} · ${lengthOf(v)}`} /> },
    { name: '영상 상태', width: 126, show: (v) => <StatusBadge video={v} /> },
    { name: '화면 해설', width: 126, show: (v) => <TrackBadge video={v} track="description" /> },
    { name: '자막', width: 126, show: (v) => <TrackBadge video={v} track="captions" /> },
    { name: '올린 시각', width: 126, show: (v) => shortTime(v.created_at) },
    { name: '할 일', width: 134, show: (v) => (failedOf(v) ? <Button look="line" aria-label={`${v.title} 다시 처리`} onClick={() => setRetrying(v)}>다시 처리</Button> : none) },
  ]
  return (
    <>
      <Head title="영상 처리 현황" actions={<Button onClick={() => reload()}>새로 고침</Button>}>올라온 영상을 변환하고 화면 해설과 자막을 만드는 순서입니다. 영상 한 개는 한 번만 처리합니다.</Head>
      <Failure error={error} reload={reload} />
      <div className="filters">
        <Chips label="처리 상태" value={filter.work} choices={Object.entries(WORKS).map(([key, name]) => [key, name, data?.counts[key]])} onChange={(work) => set({ work })} />
        <Select label="순서" value={filter.sort} choices={[['new', '최근 올린 순'], ['old', '오래된 순']]} onChange={(sort) => set({ sort })} />
      </div>
      {data && <Rows label="영상 처리 현황" columns={columns} rows={data.items} keyOf={(v) => v.video_id} />}
      {data && <Pager page={filter.page} next={data.next_page} onChange={(page) => set({ page })} />}
      <p className="note">소리 없음은 들리는 소리가 없어 자막을 만들지 않은 영상입니다. 자막이 실패해도 영상은 볼 수 있고, 시청 화면의 자막 버튼만 꺼집니다.</p>
      {retrying && <Retry video={retrying} type={failedOf(retrying)} reload={reload} onClose={() => setRetrying(null)} />}
    </>
  )
}

export function Videos() {
  const [filter, set, query] = useFilter({ origin: 'all', category: 'all', status: 'all', q: '' })
  const { data, error, reload } = useLoad(`/admin/videos?${query}`)
  const action = useAction(reload)
  // 누른 뒤에도 같은 버튼이 남아서 초점이 사라지지 않아요.
  function manage(v) {
    if (v.status !== 'published' && v.status !== 'hidden') return none
    const open = v.status === 'published'
    const name = open ? '공개 중지' : '다시 공개'
    const run = () => action.run([[`/admin/videos/${encodeURIComponent(v.video_id)}/${open ? 'hide' : 'show'}`]], open ? '공개를 멈췄습니다.' : '다시 공개했습니다.')
    return <Button look={open ? 'danger' : 'line'} aria-label={`${v.title} ${name}`} onClick={run}>{name}</Button>
  }
  const columns = [
    { name: '영상', show: (v) => <Name title={v.title} sub={v.channel} /> },
    { name: '구분 · 이용 조건', width: 156, show: (v) => (v.origin === 'upload' ? '직접 올림' : `수집 · ${v.license}`) },
    { name: '분류', width: 76, show: (v) => v.category },
    { name: '상태', width: 126, show: (v) => <StatusBadge video={v} /> },
    { name: '조회수', width: 86, right: true, show: (v) => number(v.view_count) },
    { name: '관리', width: 154, indent: true, show: manage },
  ]
  return (
    <>
      <Head title="영상 관리" actions={<Search label="제목이나 채널로 찾기" onChange={(q) => set({ q })} />}>올라온 영상을 찾고, 문제가 있는 영상의 공개를 멈춥니다. 영상을 지우지는 않습니다.</Head>
      <Failure error={error} reload={reload} />
      <Failure error={action.error} />
      <div className="filters">
        <Chips label="구분" value={filter.origin} choices={[['all', '전체'], ['upload', '직접 올림'], ['collected', '수집']]} onChange={(origin) => set({ origin })} />
        <Select label="분류" value={filter.category} choices={[['all', '모든 분류'], ...CATEGORIES.map((name) => [name, name])]} onChange={(category) => set({ category })} />
        <Select label="상태" value={filter.status} choices={[['all', '모든 상태'], ...Object.entries(STATUS).map(([key, { name }]) => [key, name])]} onChange={(status) => set({ status })} />
      </div>
      {data && <Rows label="영상" columns={columns} rows={data.items} keyOf={(v) => v.video_id} />}
      {data && <Pager page={filter.page} next={data.next_page} onChange={(page) => set({ page })} />}
    </>
  )
}
