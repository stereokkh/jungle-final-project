import { useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { Bars, Box, Chips, Find, Listen, Page, Pager, Stats } from './ui'

const MONTH = [['this', '이번 달'], ['last', '지난달'], ['pick', '기간 고르기']] as const
const SHOW = [['all', '전체'], ['message', '메시지 있는 것만']] as const
const ORDER = [['new', '최근 순'], ['big', '금액 큰 순']] as const
const BY_LIVE: [string, string][] = [['겨울 국 끓이기 · 12/22', '156,000원'], ['함께 만드는 김장 · 12/20', '128,000원'], ['퇴근길 질문 · 12/19', '286,000원'], ['반찬 라이브 · 12/17', '264,000원'], ['두부 요리 모음 · 12/9', '238,000원'], ['첫눈 오는 날 찌개 · 12/5', '212,000원']]
const PAID: [string, string][] = [['12월 10일 · 11월에 받은 후원', '1,035,000원 · 보냄'], ['11월 10일 · 10월에 받은 후원', '855,000원 · 보냄'], ['10월 10일 · 9월에 받은 후원', '756,000원 · 보냄']]
// [때, 시청자, 금액(원), 메시지, 소리로 읽음, 방송, 고마움을 보낸 날]
const GIFTS: [string, string, number, string, string, string, string][] = [
  ['12/22 20:31', '시청자1', 30000, '국물이 정말 맑아요', '읽음', '겨울 국 끓이기', '12월 23일'],
  ['12/22 20:24', '시청자6', 8000, '저도 따라 해 볼게요', '읽음', '겨울 국 끓이기', ''],
  ['12/22 20:15', '시청자2', 5000, '퇴근길에 힘이 나요', '읽음', '겨울 국 끓이기', ''],
  ['12/22 19:58', '시청자5', 10000, '해설 덕분에 잘 들려요', '읽음', '겨울 국 끓이기', ''],
  ['12/22 19:40', '익명', 1000, '', '안 읽음', '겨울 국 끓이기', ''],
  ['12/22 19:32', '달빛산책', 2000, '처음 왔어요, 반가워요', '읽음', '겨울 국 끓이기', ''],
]

// 수익 창출(Figma S10). 시청자가 보낸 후원과 정산을 본다. 후원·결제는 원 단위(12/29 결정).
// 전에 있던 「후원 내역」 화면을 이 화면으로 바꿨다(메뉴: 수익 관리 > 수익 창출)
export default function RevenuePage() {
  const titleRef = usePage('수익 창출')
  const [month, setMonth] = useState<(typeof MONTH)[number][0]>('this')
  const [show, setShow] = useState<(typeof SHOW)[number][0]>('all')
  const [order, setOrder] = useState<(typeof ORDER)[number][0]>('new')
  const [find, setFind] = useState('')
  const [thanked, setThanked] = useState<Record<string, string>>({ '12/22 20:31': '12월 23일' })
  const rows = GIFTS.filter(([, name, , message]) => (show === 'all' || message) && (name.includes(find.trim()) || message.includes(find.trim())))
    .sort((a, b) => (order === 'big' ? b[2] - a[2] : 0))
  return (
    <Page title="수익 창출" titleRef={titleRef} sub="시청자가 보낸 후원과 정산을 봐요. 구독은 무료라 수익에 들어가지 않아요.">
      <div className="st-filters"><Chips label="기간" options={MONTH} value={month} onChange={(value) => { setMonth(value); if (value === 'pick') announce('기간 고르기는 아직 준비 중입니다.') }} /></div>
      <Listen text="12월에 312명이 모두 1,284,000원을 후원했어요. 지금까지 받을 돈은 1,155,600원이에요(세금 빼기 전)." />
      <Stats items={[['이번 달 후원 (12/23까지)', '1,284,000원', '11월보다 134,000원 많아요'], ['지금까지 받을 돈', '1,155,600원', '1월 10일 · 수수료 10%를 뺀 돈, 세금 빼기 전'], ['후원한 시청자', '312명', '모두 468번 · 한 사람이 평균 4,115원']]} />
      <div className="st-two">
        <Bars title="달마다 받은 후원" className="st-tight" data={[['8월', 72, '72만'], ['9월', 84, '84만'], ['10월', 95, '95만'], ['11월', 115, '115만'], ['12월', 128, '128만']]} />
        <Box title="방송마다 받은 후원">
          <ul className="st-rows-plain">{BY_LIVE.map(([name, value]) => <li key={name}><span>{name}</span><b>{value}</b></li>)}</ul>
        </Box>
        <Box title="지난 정산" actions={<button type="button" className="button st-outline" onClick={() => announce('정산 내역 파일은 아직 만들 수 없습니다.')}>정산 내역 내려받기</button>}>
          <ul className="st-rows-plain">{PAID.map(([name, value]) => <li key={name}><span>{name}</span><b>{value}</b></li>)}</ul>
          <p className="st-hint" style={{ marginTop: '0.5rem' }}>보낸 돈은 수수료 10%를 뺀 금액이에요. 세금 빼기 전이에요.</p>
        </Box>
        <Box title="정산 받을 정보">
          <ul className="st-rows-plain">
            <li><span>받을 계좌</span><b>등록됨</b></li><li><span>본인 확인</span><b>끝남</b></li><li><span>세금 정보</span><b>확인됨</b></li>
          </ul>
          <button type="button" className="button st-outline" onClick={() => announce('정보 바꾸기는 아직 준비 중입니다.')}>정보 바꾸기</button>
        </Box>
      </div>
      <Box title="후원 받기 상태" actions={<Link to="/studio/live/settings" className="button st-outline">설정에서 바꾸기</Link>}>
        <p className="st-hint">켜짐 · 1,000원부터 100,000원까지 받을 수 있어요. 후원 메시지는 화면에 글로 나오고, 채팅 듣기를 켜면 나에게만 들려요.</p>
      </Box>
      <div className="st-filters">
        <Chips label="보기" shown options={SHOW} value={show} onChange={setShow} />
        <Chips label="순서" shown options={ORDER} value={order} onChange={setOrder} />
        <Find label="이름이나 메시지 찾기" value={find} onChange={setFind} />
      </div>
      <Box title="받은 후원" className="st-focus">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr>{['때', '시청자', '금액', '메시지', '소리로 읽음', '방송'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {rows.map(([when, name, amount, message, read, live]) => (
                <tr key={when}>
                  <th scope="row" data-label="때">{when}</th><td data-label="시청자">{name}</td><td data-label="금액">{amount.toLocaleString('ko-KR')}원</td>
                  <td data-label="메시지">{message || '(메시지 없음)'}</td><td data-label="소리로 읽음">{read}</td><td data-label="방송">{live}</td>
                  <td><div className="st-cells">
                    {name === '익명' ? null : thanked[when]
                      ? <span className="button st-sent">보냄 · {thanked[when]}</span>
                      : <button type="button" className="button st-outline" onClick={() => { setThanked({ ...thanked, [when]: '오늘' }); announce(`${name}님에게 고마움을 전했습니다.`) }}>고마움 전하기<span className="sr-only">: {name}</span></button>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Box>
      <Pager total="78쪽" />
    </Page>
  )
}
