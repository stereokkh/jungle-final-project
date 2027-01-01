import { useState } from 'react'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { Bars, Box, Chips, Find, Listen, Page, Pager, Stats, SwitchRow, useToggles } from './ui'

// 시청자 관리 묶음(Figma S15 팔로워, S16 구독자, S17 활동 제한). 이름·숫자는 모두 예시다

// 표 한 줄의 [활동 제한] 또는 [제한 풀기]. 누르면 바로 바뀌고 결과를 알린다
function RestrictButton({ name, restricted, onChange }: { name: string; restricted: boolean; onChange: () => void }) {
  return (
    <button type="button" className={restricted ? 'button st-blue-line' : 'button st-danger'} onClick={() => {
      onChange(); announce(restricted ? `${name}님의 제한을 풀었습니다.` : `${name}님을 10분 동안 제한했습니다. [제한 풀기]로 되돌릴 수 있습니다.`)
    }}>{restricted ? '제한 풀기' : '활동 제한'}<span className="sr-only">: {name}</span></button>
  )
}

const FOLLOW_SHOW = [['all', '전체'], ['sub', '구독 중'], ['follow', '팔로우만'], ['limit', '활동 제한 중']] as const
const FOLLOW_ORDER = [['new', '최근 순'], ['old', '오래된 순'], ['often', '자주 본 순']] as const
// [이름, 팔로우한 날, 마지막으로 본 날, 28일 동안 본 횟수, 방송 알림, 상태]
const FOLLOWERS = [
  ['밝은하루', '12월 23일', '오늘', '3번', '받음', '구독 중'], ['달빛산책', '12월 23일', '오늘', '2번', '받음', '팔로우만'],
  ['시청자4', '12월 23일', '오늘', '5번', '받음', '구독 중'], ['초록우산', '12월 22일', '어제', '1번', '안 받음', '팔로우만'],
  ['파도', '12월 22일', '오늘', '4번', '받음', '팔로우만'], ['시청자9', '12월 22일', '어제', '2번', '안 받음', '활동 제한 중'],
  ['소리없는밤', '12월 22일', '어제', '3번', '받음', '구독 중'], ['시청자7', '12월 22일', '어제', '2번', '받음', '팔로우만'],
]

export function FollowersPage() {
  const titleRef = usePage('팔로워')
  const [show, setShow] = useState<(typeof FOLLOW_SHOW)[number][0]>('all')
  const [order, setOrder] = useState<(typeof FOLLOW_ORDER)[number][0]>('new')
  const [find, setFind] = useState('')
  const [limited, setLimited] = useState(['시청자9'])
  const state = (name: string, base: string) => (limited.includes(name) ? '활동 제한 중' : base === '활동 제한 중' ? '팔로우만' : base)
  const rows = FOLLOWERS.filter(([name, , , , , base]) => {
    const now = state(name, base)
    return name.includes(find.trim()) && (show === 'all' || (show === 'sub' && now === '구독 중') || (show === 'follow' && now === '팔로우만') || (show === 'limit' && now === '활동 제한 중'))
  })
  return (
    <Page title="팔로워" titleRef={titleRef} sub="내 채널을 팔로우한 사람을 봐요. 방송 시작 알림을 받을 수 있어요. 팔로우와 구독은 모두 무료예요.">
      <Listen text="팔로워는 모두 1만 8,200명이에요. 지난 28일 동안 540명이 늘었어요." />
      <Stats items={[['모든 팔로워', '1만 8,200명', '어제보다 3명 늘었어요'], ['새로 온 팔로워', '620명', '지난 28일'], ['떠난 팔로워', '80명', '지난 28일'], ['구독도 하는 팔로워', '1만 1,050명', '10명 중 6명꼴']]} />
      <Bars title="주마다 늘어난 팔로워 (떠난 사람을 뺀 수)" data={[['11/26~12/2', 96, '96명'], ['12/3~9', 122, '122명'], ['12/10~16', 144, '144명'], ['12/17~23', 178, '178명']]} />
      <div className="st-filters st-filters-split">
        <Chips label="보기" shown options={FOLLOW_SHOW} value={show} onChange={setShow} />
        <Chips label="순서" shown options={FOLLOW_ORDER} value={order} onChange={setOrder} />
        <Find label="이름으로 찾기" value={find} onChange={setFind} />
      </div>
      <Box title="팔로워 목록" className="st-focus">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr>{['이름', '팔로우한 날', '마지막으로 본 날', '28일 동안 본 횟수', '방송 알림', '상태'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {rows.map(([name, since, last, times, alarm, base]) => (
                <tr key={name}>
                  <th scope="row" data-label="이름">{name}</th><td data-label="팔로우한 날">{since}</td><td data-label="마지막으로 본 날">{last}</td>
                  <td data-label="28일 동안 본 횟수">{times}</td><td data-label="방송 알림">{alarm}</td><td data-label="상태">{state(name, base)}</td>
                  <td><div className="st-cells"><RestrictButton name={name} restricted={limited.includes(name)} onChange={() => setLimited(limited.includes(name) ? limited.filter((item) => item !== name) : [...limited, name])} /></div></td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && <p className="st-hint">찾는 팔로워가 없어요.</p>}
        </div>
      </Box>
      <Pager total="2,275쪽" />
    </Page>
  )
}

const SUB_SHOW = [['all', '전체'], ['new', '새 구독자'], ['year', '1년 넘음'], ['left', '그만둔 사람']] as const
const SUB_ORDER = [['new', '최근 순'], ['gift', '후원 많은 순'], ['long', '오래 구독한 순']] as const
// [이름, 구독 시작, 구독 기간, 새 소식 알림, 보낸 후원(28일), 고마움을 보낸 날]
const SUBS = [
  ['시청자1', '3월 8일', '9개월', '받음', '30,000원', '12월 23일'], ['시청자5', '지난해 11월 4일', '1년 1개월', '받음', '20,000원', ''],
  ['시청자2', '6월 30일', '5개월', '안 받음', '12,000원', ''], ['밝은하루', '12월 23일', '오늘 시작', '받음', '10,000원', '12월 23일'],
  ['시청자6', '1월 20일', '11개월', '받음', '8,000원', ''], ['국물사랑', '8월 21일', '4개월', '받음', '8,000원', ''],
  ['집밥최고', '12월 11일', '12일', '받음', '8,000원', ''], ['시청자11', '9월 2일', '3개월', '받음', '8,000원', ''],
]

export function SubscribersPage() {
  const titleRef = usePage('구독자')
  const [show, setShow] = useState<(typeof SUB_SHOW)[number][0]>('all')
  const [order, setOrder] = useState<(typeof SUB_ORDER)[number][0]>('gift')
  const [find, setFind] = useState('')
  const [thanked, setThanked] = useState<Record<string, string>>(Object.fromEntries(SUBS.filter((row) => row[5]).map((row) => [row[0], row[5]])))
  const [limited, setLimited] = useState<string[]>([])
  const rows = SUBS.filter(([name, , length]) => name.includes(find.trim()) && (show === 'all' || (show === 'new' && /일|오늘/.test(length)) || (show === 'year' && length.startsWith('1년'))))
  return (
    <Page title="구독자" titleRef={titleRef} sub="내 채널을 구독한 사람을 봐요. 새 영상과 클립 소식도 받을 수 있어요. 구독은 무료예요.">
      <Listen text="구독자는 모두 1만 2,480명이에요. 지난 28일 동안 320명이 늘었어요." />
      <Stats items={[['모든 구독자', '1만 2,480명', '어제보다 12명 늘었어요'], ['새 구독자', '410명', '지난 28일'], ['그만둔 구독자', '90명', '지난 28일'], ['평균 구독 기간', '7개월', '한 달 전보다 조금 길어요']]} />
      <Bars title="구독 기간별 사람 수" data={[['1개월 안', 410, '410명'], ['1~3개월', 2650, '2,650명'], ['4~6개월', 4120, '4,120명'], ['7~12개월', 3300, '3,300명'], ['1년 넘음', 2000, '2,000명']]} />
      <div className="st-filters st-filters-split">
        <Chips label="보기" shown options={SUB_SHOW} value={show} onChange={setShow} />
        <Chips label="순서" shown options={SUB_ORDER} value={order} onChange={setOrder} />
        <Find label="이름으로 찾기" value={find} onChange={setFind} />
      </div>
      <Box title="구독자 목록" className="st-focus">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr>{['이름', '구독 시작', '구독 기간', '새 소식 알림', '보낸 후원 (28일)'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {(show === 'left' ? [] : rows).map(([name, since, length, alarm, gift]) => (
                <tr key={name}>
                  <th scope="row" data-label="이름">{name}</th><td data-label="구독 시작">{since}</td><td data-label="구독 기간">{length}</td><td data-label="새 소식 알림">{alarm}</td><td data-label="보낸 후원">{gift}</td>
                  <td><div className="st-cells">
                    {thanked[name]
                      ? <span className="button st-sent">보냄 · {thanked[name]}</span>
                      : <button type="button" className="button st-outline" onClick={() => { setThanked({ ...thanked, [name]: '오늘' }); announce(`${name}님에게 고마움을 전했습니다.`) }}>고마움 전하기<span className="sr-only">: {name}</span></button>}
                    <RestrictButton name={name} restricted={limited.includes(name)} onChange={() => setLimited(limited.includes(name) ? limited.filter((item) => item !== name) : [...limited, name])} />
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
          {show === 'left' && <p className="st-hint">그만둔 구독자 목록은 아직 준비 중이에요.</p>}
        </div>
      </Box>
      <Pager total="1,560쪽" note="[고마움 전하기]를 누르면 그 사람에게만 알림으로 인사가 가요. 수익 창출 화면에도 “보냄”으로 표시돼요." />
    </Page>
  )
}

const LIMIT_SHOW = [['now', '제한 중 5'], ['done', '풀린 사람 12']] as const
// [이름, 이유, 제한한 때, 기간, 남은 시간]
const LIMITED = [
  ['시청자9', '같은 광고 글을 계속 올림', '어제 20:20', '하루', '2시간'], ['시청자21', '같은 말을 계속 올림', '어제 20:40', '하루', '3시간'],
  ['시청자15', '비하하는 말을 함', '12월 20일', '풀어 줄 때까지', '정해지지 않음'], ['시청자18', '욕을 함', '12월 19일', '풀어 줄 때까지', '정해지지 않음'],
  ['시청자30', '다른 사람을 괴롭힘', '12월 17일', '30일', '24일'],
]
const RECENT = [['어제 20:40', '시청자21님을 하루 동안 제한했어요'], ['어제 20:20', '시청자9님을 하루 동안 제한했어요'], ['12월 21일', '시청자12님의 제한을 풀었어요']]

export function RestrictedPage() {
  const titleRef = usePage('활동 제한')
  const [show, setShow] = useState<(typeof LIMIT_SHOW)[number][0]>('now')
  const [find, setFind] = useState('')
  const [list, setList] = useState(LIMITED)
  const [auto, flip] = useToggles({ hide: true, repeat: true, link: true })
  const rows = list.filter(([name]) => name.includes(find.trim()))
  return (
    <Page title="활동 제한" titleRef={titleRef} sub="채팅, 후원 메시지, 클립 만들기를 막은 사람을 보고, 기간을 바꾸거나 풀어 줘요." actions={
      <button type="button" className="button primary" onClick={() => announce('사람 직접 추가하기 창은 아직 준비 중입니다.')}>사람 직접 추가하기</button>
    }>
      <Listen text={`지금 ${list.length}명을 제한하고 있어요. 시청자9님은 2시간 뒤에 자동으로 풀려요.`} />
      <Stats items={[['제한 중', `${list.length}명`, '어제 2명 늘었어요'], ['곧 풀리는 사람', '2명', '오늘 안에'], ['풀린 사람', '12명', '지난 28일']]} />
      <div className="st-filters">
        <Chips label="보기" shown options={LIMIT_SHOW} value={show} onChange={setShow} />
        <Find label="이름으로 찾기" value={find} onChange={setFind} />
      </div>
      <Box title={show === 'now' ? '제한 중인 사람' : '풀린 사람'}>
        {show === 'done' ? <p className="st-hint">풀린 사람 목록은 아직 준비 중이에요.</p> : (
          <div className="st-scroll">
            <table className="st-table">
              <thead><tr>{['이름', '이유', '제한한 때', '기간', '남은 시간', '누가'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
              <tbody>
                {rows.map(([name, why, when, period, left]) => (
                  <tr key={name}>
                    <th scope="row" data-label="이름">{name}</th><td data-label="이유">{why}</td><td data-label="제한한 때">{when}</td><td data-label="기간">{period}</td><td data-label="남은 시간">{left}</td><td data-label="누가">나</td>
                    <td><div className="st-cells">
                      <button type="button" className="button st-outline" onClick={() => announce(`${name}님의 문제가 된 채팅: ${why}`)}>채팅 보기<span className="sr-only">: {name}</span></button>
                      <button type="button" className="button st-outline" onClick={() => announce('기간 바꾸기 창은 아직 준비 중입니다.')}>기간 바꾸기<span className="sr-only">: {name}</span></button>
                      <button type="button" className="button st-blue-line" onClick={() => { setList(list.filter((row) => row[0] !== name)); announce(`${name}님의 제한을 풀었습니다.`) }}>풀기<span className="sr-only">: {name}</span></button>
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Box>
      <div className="st-two">
        <Box title="자동으로 막기" className="st-focus">
          <div className="st-switch-list">
            <SwitchRow title="비하하는 말 가리기" hint="지난 28일 동안 38개를 가렸어요" checked={auto.hide} onChange={() => flip('hide')} />
            <SwitchRow title="같은 글을 계속 올리면 10분 제한" hint="1분에 5번 넘게 올릴 때" checked={auto.repeat} onChange={() => flip('repeat')} />
            <SwitchRow title="링크 막기" hint="채팅에 인터넷 주소를 못 쓰게 해요" checked={auto.link} onChange={() => flip('link')} />
          </div>
          <p style={{ margin: '0.875rem 0 0.5rem' }}><b>막을 낱말: 8개</b></p>
          <div className="st-row">
            <button type="button" className="button st-outline" onClick={() => announce('가려진 채팅은 방송 중 화면에서 볼 수 있습니다.')}>가려진 채팅 보기</button>
            <button type="button" className="button st-outline" onClick={() => announce('막을 낱말은 설정 화면에서 바꿉니다.')}>막을 낱말 바꾸기</button>
          </div>
          <p className="st-hint" style={{ marginTop: '0.75rem' }}>[설정]의 채팅 설정과 같은 값이에요. 한쪽을 바꾸면 함께 바뀌어요.</p>
        </Box>
        <Box title="최근에 한 일">
          <ul className="st-lines" role="list">
            {RECENT.map(([when, what]) => (
              <li key={what} className="st-line">
                <div className="st-grow"><span className="st-meta">{when}</span>{what}</div>
                <button type="button" className="button st-blue-line" onClick={() => announce(`되돌렸습니다: ${what}`)}>되돌리기<span className="sr-only">: {what}</span></button>
              </li>
            ))}
          </ul>
          <p className="st-hint" style={{ margin: '0.875rem 0' }}>되돌리면 결과를 소리와 글로 알려 줘요.</p>
          <p><b>제한하면 못 하는 일</b></p>
          <p className="st-hint">채팅 쓰기, 후원 메시지 보내기, 클립 만들기를 못 해요. 방송은 계속 볼 수 있어요.</p>
          <p className="st-hint" style={{ marginTop: '0.5rem' }}>새로 제한하거나 풀 때는 확인 창이 먼저 열려요.</p>
        </Box>
      </div>
    </Page>
  )
}

// 권한 관리(Figma S7). 믿는 사람에게 채팅 관리를 맡기고, 언제든 그만 맡긴다.
// Figma에서는 「보관 · 사이드바에 없는 화면」에 있었지만 KAL님 요청(12/30)으로 메뉴에 넣었다.
const MANAGERS = [
  ['김하늘', '채팅을 살펴 주는 사람', '쓰는 중'],
  ['박도윤', '바쁠 때 채팅을 함께 보는 사람', '쓰는 중'],
  ['이서연', '함께 방송하는 사람', '초대를 기다리는 중'],
]

export function ManagersPage() {
  const titleRef = usePage('권한 관리')
  const [list, setList] = useState(MANAGERS)
  const [given, setGiven] = useState<Record<string, boolean>>({ 김하늘: true, 박도윤: true, 이서연: true })
  function stop(name: string) {
    if (!window.confirm(`${name}님에게 맡긴 일을 그만 맡길까요?`)) return
    setList(list.filter(([who]) => who !== name))
    announce(`${name}님에게 맡긴 일을 거뒀습니다.`)
  }
  return (
    <Page title="권한 관리" titleRef={titleRef} sub="믿는 사람에게 채널 일을 맡겨요. 맡긴 일만 할 수 있고, 언제든 그만 맡길 수 있어요." actions={
      <button type="button" className="button primary" onClick={() => announce('사람 추가하기 창은 아직 준비 중입니다.')}>사람 추가하기</button>
    }>
      <Box>
        {list.length === 0 ? <p className="st-hint">아직 일을 맡긴 사람이 없어요.</p> : (
          <div className="st-scroll">
            <table className="st-table">
              <caption className="sr-only">일을 맡긴 사람</caption>
              <thead><tr>{['사람', '채팅 관리', '지금 상태'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
              <tbody>
                {list.map(([name, role, state]) => (
                  <tr key={name}>
                    <th scope="row" data-label="사람"><div>{name}<span className="st-meta">{role}</span></div></th>
                    <td data-label="채팅 관리">
                      <button type="button" className="st-chip" aria-pressed={given[name]} onClick={() => {
                        setGiven({ ...given, [name]: !given[name] })
                        announce(given[name] ? `${name}님의 채팅 관리를 껐습니다.` : `${name}님에게 채팅 관리를 맡겼습니다.`)
                      }}>{given[name] ? '맡김' : '안 맡김'}<span className="sr-only">: {name}님 채팅 관리</span></button>
                    </td>
                    <td data-label="지금 상태">{state}</td>
                    <td><div className="st-cells">
                      <button type="button" className="button st-danger" onClick={() => stop(name)}>그만 맡기기<span className="sr-only">: {name}</span></button>
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Box>
      <Box title="맡길 수 있는 일">
        <p>채팅 관리: 채팅을 멈추고, 문제 있는 시청자의 활동을 제한해요.</p>
        <p>[그만 맡기기]를 누르면 맡긴 일을 바로 거둘 수 있어요.</p>
        <p className="st-hint">방송 끝내기, 후원 내역, 송출 키는 맡긴 사람에게 보이지 않아요.</p>
      </Box>
    </Page>
  )
}
