import { useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { PERIODS } from './LiveStatsPage'
import { Bars, Box, Chips, Listen, Page, Ratios } from './ui'

// 분석 개요(Figma S8). 채널 전체 숫자를 한 화면에서 보고, [모두 보기]로 자세한 분석에 간다.
// Figma에서는 「보관 · 사이드바에 없는 화면」에 있었지만 KAL님 요청(12/30)으로 메뉴에 넣었다. 숫자는 모두 예시다.
const TABS = [['all', '개요'], ['content', '콘텐츠'], ['viewers', '시청자']] as const

export default function StatsOverviewPage() {
  const titleRef = usePage('분석')
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('all')
  const [period, setPeriod] = useState<(typeof PERIODS)[number][0]>('28')
  return (
    <Page title="분석" titleRef={titleRef}>
      <div className="st-filters"><Chips label="보기" options={TABS} value={tab} onChange={setTab} /></div>
      <div className="st-filters">
        <h2 className="st-inline-title">주요 숫자</h2>
        <Chips label="기간" options={PERIODS} value={period} onChange={(value) => { setPeriod(value); if (value === 'pick') announce('기간 고르기는 아직 준비 중입니다.') }} />
      </div>
      <Listen text="지난 28일 동안 18만 번 봤어요. 그 전 28일보다 2만 번 늘었고, 구독자는 320명 늘었어요." />

      {tab === 'all' && (
        <div className="st-overview">
          <div className="st-overview-main">
            <Bars title="조회수" value="18만 회" data={[['11/24~30', 32000, '3.2만'], ['12/1~7', 39000, '3.9만'], ['12/8~14', 50000, '5.0만'], ['12/15~21', 59000, '5.9만']]} />
            <Box title="시청 시간">
              <p className="st-big">1만 9천 시간</p>
              <p className="st-hint">한 번에 평균 6분 20초</p>
            </Box>
            <Box title="늘어난 구독자">
              <p className="st-big">320명</p>
              <p className="st-hint">그 전 28일보다 40명 많음</p>
            </Box>
          </div>
          <div className="st-overview-side">
            <Box title="지난 48시간 조회수">
              <p className="st-big">1만 2천 회</p>
              <p className="st-hint">가장 많이 본 때: 어제 저녁 8시</p>
            </Box>
            <Box title="지금 구독자">
              <p className="st-big">1만 2,480명</p>
            </Box>
            <Box title="지금 많이 보는 영상">
              <ul className="st-picks" role="list">
                <li><b>요리 초보도 30분이면 끝나는 저녁 3가지</b><span className="st-hint">지난 48시간 5천 회</span></li>
                <li><b>함께 만드는 김장</b><span className="st-hint">지난 48시간 1천 회</span></li>
              </ul>
            </Box>
          </div>
        </div>
      )}

      {tab !== 'viewers' && (
        <section aria-labelledby="overview-content">
          <div className="st-section-head">
            <h2 id="overview-content">콘텐츠</h2>
            <Link to="/studio/stats/videos" className="button st-outline">모두 보기<span className="sr-only">: 동영상 분석</span></Link>
          </div>
          <div className="st-three">
            <Ratios title="최근 영상 성적" sub="올린 뒤 지금까지" rows={[['조회수', '12만 회'], ['평균 본 시간', '6분 40초'], ['좋아요', '1.2천 개']]} />
            <Ratios title="인기 콘텐츠" sub="조회수 · 지난 28일" rows={[['저녁 3가지', '12만 회'], ['5분 반찬 3종', '4만 회'], ['냉장고 정리법', '2만 회']]} />
            <Ratios title="시청자가 찾아온 길" sub="조회수 · 지난 28일" rows={[['추천 영상', '52%'], ['검색', '31%'], ['내 채널', '17%']]} />
          </div>
        </section>
      )}

      {tab !== 'content' && (
        <section aria-labelledby="overview-viewers">
          <div className="st-section-head">
            <h2 id="overview-viewers">시청자</h2>
            <Link to="/studio/viewers/followers" className="button st-outline">모두 보기<span className="sr-only">: 팔로워</span></Link>
          </div>
          <div className="st-three">
            <Ratios title="월간 시청자" sub="지난 28일" rows={[['모두', '4만 1천 명'], ['새로 온 사람', '2만 6천 명'], ['다시 온 사람', '1만 5천 명']]} />
            <Ratios title="보는 방법" sub="시청 비율 · 지난 28일" rows={[['자막을 켬', '41%'], ['해설 듣기를 켬', '18%'], ['실시간 방송', '12%']]} />
            <Ratios title="많이 보는 때" sub="지난 28일" rows={[['저녁 8시~10시', '38%'], ['낮 12시~1시', '17%'], ['아침 7시~8시', '9%']]} />
          </div>
        </section>
      )}

      <p className="st-hint">자료가 모자란 칸에는 숫자 0 대신 "아직 자료가 모자라요"라고 적습니다.</p>
    </Page>
  )
}
