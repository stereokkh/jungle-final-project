import { useRef, useState } from 'react'
import { announce } from '../a11y/announce'
import { useAction, useLoad } from './api.js'
import { day, number } from './format.js'
import { Badge, Button, Chips, Dialog, Failure, Head, Pager, Rows, Search, useFilter } from './ui.jsx'

const KINDS = { member: '일반', demo: '체험', admin: '관리자' }
// 서버가 받는 글(docs/interfaces/admin.md)과 같아야 해요. 정지된 사람이 로그인할 때 그대로 봐요.
const REASONS = ['저작권 침해', '부적절한 영상', '다른 사람을 괴롭히는 글', '스팸이나 광고', '그 밖의 이용약관 위반']

function Suspend({ user, reload, onClose }) {
  const [reason, setReason] = useState('')
  const [missing, setMissing] = useState('')
  const first = useRef(null)
  const { run, error } = useAction(reload)
  return (
    <Dialog title="이용을 정지할까요?" onClose={onClose}>
      {(close) => {
        async function suspend() {
          if (!reason) {
            setMissing('정지 사유를 골라 주세요.')
            return first.current.focus()
          }
          if (!await run([[`/admin/users/${user.id}/suspend`, { reason }]])) return
          close()
          announce('이용을 정지했습니다.') // 창 안에서 알리면 창과 함께 사라져서, 닫은 뒤에 알려요
        }
        return <>
          <p>{user.name} 계정을 바로 로그아웃하고, 다시 허용할 때까지 로그인하지 못하게 합니다. 올린 영상은 그대로 보입니다.</p>
          <fieldset className="choices" aria-describedby="reason-note">
            <legend>정지 사유</legend>
            {REASONS.map((name, i) => (
              <label key={name}>
                <input ref={i === 0 ? first : undefined} type="radio" name="reason" checked={reason === name} onChange={() => { setReason(name); setMissing('') }} />
                {name}
              </label>
            ))}
          </fieldset>
          <p id="reason-note" className="note">고른 사유는 이 사람이 로그인하려고 할 때 보입니다.</p>
          <Failure error={missing || error} />
          <div className="actions">
            <Button onClick={close}>취소</Button>
            <Button look="danger" onClick={suspend}>이용 정지</Button>
          </div>
        </>
      }}
    </Dialog>
  )
}

export default function Users() {
  const [filter, set, query] = useFilter({ kind: 'all', q: '' })
  const { data, error, reload } = useLoad(`/admin/users?${query}`)
  const action = useAction(reload)
  const [suspending, setSuspending] = useState(null)
  function manage(u) {
    if (u.kind === 'admin') return <span className="quiet">—</span>
    const name = u.suspended_at ? '다시 허용' : '이용 정지'
    const run = () => (u.suspended_at ? action.run([[`/admin/users/${u.id}/restore`]], '다시 쓸 수 있게 했습니다.') : setSuspending(u))
    return <Button look={u.suspended_at ? 'line' : 'danger'} aria-label={`${u.name} ${name}`} onClick={run}>{name}</Button>
  }
  const columns = [
    { name: '이름', show: (u) => <b>{u.name}</b> },
    { name: '구분', width: 106, show: (u) => KINDS[u.kind] },
    { name: '채널', width: 176, show: (u) => u.channel ?? '—' },
    { name: '올린 영상', width: 96, right: true, show: (u) => `${number(u.videos)}개` },
    { name: '가입한 날', width: 126, indent: true, show: (u) => (u.created_at ? day(u.created_at) : '—') },
    { name: '상태', width: 176, show: (u) => (u.suspended_at ? <span className="name"><span><Badge tone="warn">이용 정지됨</Badge></span>{u.suspended_reason && <small>{u.suspended_reason}</small>}</span> : <Badge tone="good">사용 중</Badge>) },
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
      {suspending && <Suspend user={suspending} reload={reload} onClose={() => setSuspending(null)} />}
    </>
  )
}
