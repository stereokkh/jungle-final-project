import { useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { Box, Chips, Listen, Page, SwitchRow, useToggles } from './ui'

const KINDS = [['all', '전체'], ['구독', '구독'], ['팔로우', '팔로우'], ['후원', '후원'], ['클립', '클립'], ['방송', '방송'], ['동영상', '동영상'], ['신고', '신고']] as const
const SEND_TO = [['both', '팔로워와 구독자'], ['sub', '구독자만'], ['none', '보내지 않기']] as const
// 예시 자료. 알림 API가 생기면 바꾼다. [새 알림인지, 종류, 언제, 내용, 갈 곳]
const NOTICES: [boolean, string, string, string, string][] = [
  [true, '구독', '방금', '밝은하루님이 구독을 시작했어요', '/studio/viewers/subscribers'],
  [true, '팔로우', '1분 전', '밝은하루님 외 2명이 팔로우했어요', '/studio/viewers/followers'],
  [true, '클립', '20분 전', '파도님 외 1명이 클립을 만들었어요', '/studio/content/channel-clips'],
  [false, '신고', '어제', '“방송인 말실수” 클립이 신고됐어요', '/studio/content/channel-clips'],
  [false, '방송', '어제', '12월 22일 방송 리포트가 나왔어요', '/studio/stats/live'],
  [false, '후원', '어제', '시청자1님 외 후원 30건이 있었어요', '/studio/revenue'],
  [false, '구독', '2일 전', '시청자4님이 구독을 시작했어요', '/studio/viewers/subscribers'],
  [false, '후원', '3일 전', '시청자4님이 5,000원을 후원했어요', '/studio/revenue'],
  [false, '동영상', '12월 12일', '“냉장고 정리법”의 자막과 해설이 준비됐어요', '/studio/content/videos'],
]

// 알림(Figma S12). 받은 알림을 보고, 나와 시청자에게 가는 알림을 정한다
export default function LiveNoticesPage() {
  const titleRef = usePage('알림')
  const [kind, setKind] = useState<(typeof KINDS)[number][0]>('all')
  const [onlyNew, setOnlyNew] = useState(false)
  const [read, setRead] = useState(false)
  const [sendTo, setSendTo] = useState<(typeof SEND_TO)[number][0]>('both')
  const [mine, flipMine] = useToggles({ 후원: true, 구독: true, 클립: true, 리포트: true, 팔로우: true, 동영상: true, 신고: true })
  const [how, flipHow] = useToggles({ sound: false, big: false, flash: false, gather: true })
  const list = NOTICES.filter(([fresh, type]) => (kind === 'all' || type === kind) && (!onlyNew || (fresh && !read)))
  const fresh = read ? 0 : NOTICES.filter(([isNew]) => isNew).length

  return (
    <Page title="알림" titleRef={titleRef} sub="받은 알림을 보고, 나와 시청자에게 가는 알림을 정해요." actions={
      <button type="button" className="button st-outline" onClick={() => { setRead(true); announce('알림을 모두 읽음으로 표시했습니다.') }}>모두 읽음으로 표시</button>
    }>
      <Listen text={fresh ? `새 알림이 ${fresh}개 있어요. 구독 1개, 팔로우 1개, 클립 1개예요.` : '새 알림이 없어요.'} />
      <div className="st-filters"><Chips label="알림 종류" options={KINDS} value={kind} onChange={setKind} /></div>
      <div className="st-two">
        <Box title="받은 알림" className="st-focus" actions={
          <button type="button" className="button st-outline" aria-pressed={onlyNew} onClick={() => setOnlyNew(!onlyNew)}>새 알림만 보기</button>
        }>
          {list.length === 0 ? <p className="st-hint">이 종류의 알림이 없어요.</p> : (
            <ul className="st-lines" role="list">
              {list.map(([isNew, type, when, text, to]) => (
                <li key={text} className={isNew && !read ? 'st-line new' : 'st-line'}>
                  <div className="st-grow"><span className="st-meta">{isNew && !read ? '새 알림' : '읽음'} · {type} · {when}</span>{text}</div>
                  <Link to={to} className="button">보기<span className="sr-only">: {text}</span></Link>
                </li>
              ))}
            </ul>
          )}
          <p className="st-hint" style={{ marginTop: '1rem' }}>알림은 30일 동안 볼 수 있어요.</p>
          <button type="button" className="button st-outline" onClick={() => announce('예시 자료라 지난 알림은 더 없습니다.')}>지난 알림 더 보기</button>
        </Box>
        <div>
          <Box title="내가 받을 알림">
            <div className="st-switch-list">
              <SwitchRow title="후원" hint="후원이 오면 알려 줘요" checked={mine.후원} onChange={() => flipMine('후원')} />
              <SwitchRow title="구독" hint="새 구독자가 생기면 알려 줘요" checked={mine.구독} onChange={() => flipMine('구독')} />
              <SwitchRow title="클립" hint="누가 내 방송으로 클립을 만들면 알려 줘요" checked={mine.클립} onChange={() => flipMine('클립')} />
              <SwitchRow title="방송 리포트" hint="방송 결과가 나오면 알려 줘요" checked={mine.리포트} onChange={() => flipMine('리포트')} />
              <SwitchRow title="팔로우" hint="새 팔로워가 생기면 알려 줘요" checked={mine.팔로우} onChange={() => flipMine('팔로우')} />
              <SwitchRow title="동영상" hint="올린 영상이 준비되면 알려 줘요" checked={mine.동영상} onChange={() => flipMine('동영상')} />
              <SwitchRow title="신고" hint="내 채널의 클립이 신고되면 알려 줘요" checked={mine.신고} onChange={() => flipMine('신고')} />
            </div>
          </Box>
          <Box title="알림 받는 방법">
            <div className="st-switch-list">
              <SwitchRow title="소리로 받기" hint="알림 내용을 읽어 줘요" checked={how.sound} onChange={() => flipHow('sound')} />
              <SwitchRow title="큰 글자로 받기" hint="화면에 크게 보여 줘요" checked={how.big} onChange={() => flipHow('big')} />
              <SwitchRow title="화면 테두리 깜빡이기" hint="한 번만 천천히 깜빡여요" checked={how.flash} onChange={() => flipHow('flash')} />
              <SwitchRow title="방송 중에는 모아서 받기" hint="연결 끊김, 마이크 꺼짐만 바로 알려 줘요" checked={how.gather} onChange={() => flipHow('gather')} />
            </div>
            <p className="st-hint" style={{ marginTop: '0.75rem' }}><b className="st-strong">이 설정은 이 기기에만 저장됩니다.</b></p>
          </Box>
        </div>
      </div>
      <Box title="시청자에게 보내는 방송 시작 알림">
        <div className="st-field">
          <label className="st-label" htmlFor="start-note">알림 글</label>
          <div className="st-input-row">
            <input id="start-note" className="st-input" defaultValue="집밥연구소가 방송을 시작했어요. 함께 요리해요!" />
            <button type="button" className="button st-outline" onClick={() => announce('미리 보기: 집밥연구소가 방송을 시작했어요. 함께 요리해요!')}>미리 보기</button>
            <button type="button" className="button primary" onClick={() => announce('방송 시작 알림 글을 저장했습니다.')}>저장하기</button>
          </div>
        </div>
        <div className="st-field"><span className="st-label">받는 사람</span><Chips label="받는 사람" options={SEND_TO} value={sendTo} onChange={setSendTo} /></div>
      </Box>
    </Page>
  )
}
