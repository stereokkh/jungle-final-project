import { useAction, useLoad } from './api.js'
import { day, number } from './format.js'
import { Badge, Button, Chips, Failure, Head, Pager, Rows, Search, useFilter } from './ui.jsx'

const KINDS = { member: '일반', demo: '체험', admin: '관리자' }

export default function Users() {
  const [filter, set, query] = useFilter({ kind: 'all', q: '' })
  const { data, error, reload } = useLoad(`/admin/users?${query}`)
  const action = useAction(reload)
  function manage(u) {
    if (u.kind === 'admin') return <span className="quiet">—</span>
    const name = u.suspended_at ? '다시 허용' : '이용 정지'
    const run = () => action.run([[`/admin/users/${u.id}/${u.suspended_at ? 'restore' : 'suspend'}`]], u.suspended_at ? '다시 쓸 수 있게 했습니다.' : '이용을 정지했습니다.')
    return <Button look={u.suspended_at ? 'line' : 'danger'} aria-label={`${u.name} ${name}`} onClick={run}>{name}</Button>
  }
  const columns = [
    { name: '이름', show: (u) => <b>{u.name}</b> },
    { name: '구분', width: 106, show: (u) => KINDS[u.kind] },
    { name: '채널', width: 176, show: (u) => u.channel ?? '—' },
    { name: '올린 영상', width: 96, right: true, show: (u) => `${number(u.videos)}개` },
    { name: '가입한 날', width: 126, indent: true, show: (u) => (u.created_at ? day(u.created_at) : '—') },
    { name: '상태', width: 126, show: (u) => (u.suspended_at ? <Badge tone="warn">이용 정지됨</Badge> : <Badge tone="good">사용 중</Badge>) },
    { name: '관리', width: 134, show: manage },
  ]
  return (
    <>
      <Head title="사용자 관리" actions={<Search label="이름이나 채널로 찾기" onChange={(q) => set({ q })} />}>가입한 사람과 체험 계정을 확인합니다. 시각·청각 지원 설정은 이용자의 기기에만 저장하므로 여기에 보이지 않습니다.</Head>
      <Failure error={error} reload={reload} />
      <Failure error={action.error} />
      <div className="filters">
        <Chips label="구분" value={filter.kind} choices={[['all', '전체'], ['member', '일반'], ['demo', '체험 계정'], ['admin', '관리자']].map(([key, name]) => [key, name, data?.counts[key]])} onChange={(kind) => set({ kind })} />
      </div>
      {data && <Rows label="사용자" columns={columns} rows={data.items} keyOf={(u) => u.id} />}
      {data && <Pager page={filter.page} next={data.next_page} onChange={(page) => set({ page })} />}
    </>
  )
}
