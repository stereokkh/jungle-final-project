import { Link, useLocation } from 'react-router'
import { speak } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import { Box, Page, Stats, Thumb } from './ui'

// 예시 자료. 채널 통계 API가 생기면 같은 모양의 서버 값으로 바꾼다
const CHECK: [string, string, string, string][] = [
  ['검수 대기 1건', '겨울 무 조림 — AI가 자신 없는 곳 4곳을 확인해 주세요', '검수하기', '/studio/review/v1'],
  ['새 알림 3개', '구독 1개, 팔로우 1개, 클립 1개', '알림 보기', '/studio/live/notices'],
  ['신고된 클립 1개', '“방송인 말실수” 클립을 확인해 주세요', '내 채널의 클립 보기', '/studio/content/channel-clips'],
  ['활동 제한 중 5명', '2명은 오늘 안에 자동으로 풀려요', '활동 제한 보기', '/studio/viewers/restricted'],
]
const RECENT_VIDEOS: [string, string][] = [
  ['냉장고 정리법', '12월 12일 · 조회수 1만 · 좋아요 310'],
  ['5분 반찬 3종', '12월 5일 · 조회수 3만 · 좋아요 620'],
  ['요리 초보도 30분이면 끝나는 저녁 3가지', '11월 28일 · 조회수 12만 · 좋아요 1.2천'],
]
const RECENT_DONATIONS: [string, string][] = [
  ['시청자1 · 30,000원 · 12월 22일', '국물이 정말 맑아요'],
  ['시청자6 · 8,000원 · 12월 22일', '저도 따라 해 볼게요'],
  ['시청자2 · 5,000원 · 12월 22일', '퇴근길에 힘이 나요'],
]
const REPORT = '방송을 1시간 52분 동안 했어요. 시청자가 가장 많을 때는 1,240명, 평균은 860명이었어요. 후원은 31건, 모두 156,000원이에요. 채팅은 2,310개였고 저녁 8시 20분쯤 가장 많았어요.'

// 대시보드(Figma S1). 채널 숫자 · 지금 확인할 것 · 준비 중인 영상 · 채널 접근성 · 최근 영상과 후원 · 최근 방송 리포트
// 휴대폰(Figma M4)에서는 위쪽 버튼 대신 큰 [영상 올리기]·[라이브 시작]을 먼저 보인다.
// 영상을 게시하고 오면(Figma 6-3) 맨 위에 「게시했습니다」를 보인다.
export default function DashboardPage() {
  const { state } = useLocation()
  const published = state?.published as { id: string; title: string; review: boolean } | undefined
  const titleRef = usePage(published ? '게시했습니다' : '대시보드')
  return (
    <Page title="대시보드" titleRef={titleRef} actions={
      <>
        <Link to="/studio/upload" className="button primary st-dash-actions">영상 올리기</Link>
        <Link to="/studio/live" className="button st-dash-actions">라이브 시작</Link>
      </>
    }>
      {published && (
        <div className="st-published" role="status">
          <p>「{published.title}」을 게시했습니다. {published.review ? '검수한 음성 해설과 자막이' : 'AI가 만든 음성 해설과 자막이'} 영상과 함께 공개됩니다.</p>
          <Link to={`/watch/${encodeURIComponent(published.id)}`} className="button primary">시청 화면에서 보기</Link>
        </div>
      )}
      <nav className="st-phone-start" aria-label="만들기">
        <Link to="/studio/upload" className="main"><b>영상 올리기</b><span>AI가 대사 자막⁠·⁠소리 자막⁠·⁠음성 해설을 자동으로 만듭니다.</span></Link>
        <Link to="/studio/live"><b>라이브 시작</b><span>방송 제목을 정하고 OBS로 방송합니다. 자막⁠·⁠장면 해설은 자동으로 붙습니다.</span></Link>
      </nav>
      <Stats items={[
        ['팔로워', '1만 8,200명', '지난 28일 동안 540명 늘었어요'],
        ['구독자', '1만 2,480명', '지난 28일 동안 320명 늘었어요'],
        ['조회수', '21만 회', '지난 28일 · 그 전보다 2만 회 많아요'],
        ['이번 달 후원', '1,284,000원', '312명이 보냈어요'],
      ]} />

      <Box title="지금 확인할 것">
        <ul className="st-lines" role="list">
          {CHECK.map(([title, text, button, to]) => (
            <li key={title} className="st-line">
              <b className="st-line-name">{title}</b>
              <span className="st-grow">{text}</span>
              <Link to={to} className="button">{button}</Link>
            </li>
          ))}
        </ul>
      </Box>

      <div className="st-two">
        <Box className="st-focus">
          <h2 className="st-accent-title">영상 1개를 준비하고 있어요</h2>
          <p>영상을 올리면 보기 좋게 바꾸고, AI가 자막과 해설을 만듭니다. 끝나면 알려 드려요.</p>
          <ul className="st-dots">
            <li>냉장고 정리법 — 끝남 · 자막과 해설 있음</li>
            <li>맑은 국 끓이는 법 — 준비 중 62%</li>
          </ul>
          <Link to="/studio/content/videos" className="button primary">동영상 보기</Link>
        </Box>
        <Box title="채널 접근성">
          <Meter label="음성 해설 제공 영상" value={92} />
          <Meter label="자막 제공 영상(소리 자막 포함)" value={100} />
          <p className="st-hint">지난 28일 · 해설 듣기를 켠 비율 18% · 자막을 켠 비율 41%</p>
        </Box>
        <Box title="최근 영상">
          <ul className="st-media" role="list">
            {RECENT_VIDEOS.map(([title, meta]) => <li key={title}><Thumb /><div><b>{title}</b><p className="st-hint">{meta}</p></div></li>)}
          </ul>
        </Box>
        <Box title="최근 후원">
          <ul className="st-stack" role="list">
            {RECENT_DONATIONS.map(([head, text]) => <li key={head}><b>{head}</b><p className="st-hint">{text}</p></li>)}
          </ul>
          <Link to="/studio/revenue" className="button">수익 창출 보기</Link>
        </Box>
      </div>

      <Box title="최근 방송 리포트" className="st-outlined" sub="12월 22일 “겨울 국 끓이기”">
        <p className="st-report">{REPORT}</p>
        <div className="st-row">
          <button type="button" className="button primary" onClick={() => speak(REPORT)}>듣기<span className="sr-only">: 최근 방송 리포트</span></button>
          <Link to="/studio/stats/live" className="button st-outline">라이브 분석 보기</Link>
          <span className="st-hint">위 문장을 소리로 읽어 줍니다.</span>
        </div>
      </Box>
    </Page>
  )
}

// 진행 막대. 숫자를 글로도 보여 준다
function Meter({ label, value }: { label: string; value: number }) {
  return (
    <div className="st-meter">
      <span>{label}</span>
      <div className="st-meter-row">
        <progress max={100} value={value} aria-label={label} />
        <b>{value}%</b>
      </div>
    </div>
  )
}
