import { useState } from 'react'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import { PERIODS } from './LiveStatsPage'
import { Bars, Box, Chips, Find, Listen, Page, Pager, Ratios, Stats } from './ui'

const SHOW = [['all', '전체'], ['영상', '영상만'], ['클립', '클립만']] as const
const ORDER = [['views', '많이 본 순'], ['new', '최근 순']] as const
// [제목, 종류, 조회수, 평균 본 시간, 좋아요, 자막 켬, 해설 켬]
const ROWS = [
  ['요리 초보도 30분이면 끝나는 저녁 3가지', '영상', '12만 회', '6분 40초', '1,200개', '43%', '19%'],
  ['5분 반찬 3종', '영상', '3만 회', '3분 50초', '620개', '38%', '16%'],
  ['냉장고 정리법', '영상', '1만 회', '5분 10초', '310개', '36%', '15%'],
  ['김치찌개 맛 내기', '영상', '9천 회', '5분 40초', '70개', '35%', '14%'],
  ['밥 맛있게 짓기', '영상', '8천 회', '3분 30초', '60개', '33%', '13%'],
  ['칼 가는 법', '영상', '6천 회', '4분 10초', '40개', '31%', '12%'],
]

// 동영상 분석(Figma S14). 영상과 클립을 얼마나, 누가, 어떻게 봤는지 본다
export default function VideoStatsPage() {
  const titleRef = usePage('동영상 분석')
  const [period, setPeriod] = useState<(typeof PERIODS)[number][0]>('28')
  const [show, setShow] = useState<(typeof SHOW)[number][0]>('all')
  const [order, setOrder] = useState<(typeof ORDER)[number][0]>('views')
  const [find, setFind] = useState('')
  const rows = ROWS.filter(([title, kind]) => (show === 'all' || kind === show) && title.includes(find.trim()))
  return (
    <Page title="동영상 분석" titleRef={titleRef} sub="영상과 클립을 얼마나, 누가, 어떻게 봤는지 봐요.">
      <div className="st-filters"><Chips label="기간" options={PERIODS} value={period} onChange={(value) => { setPeriod(value); if (value === 'pick') announce('기간 고르기는 아직 준비 중입니다.') }} /></div>
      <Listen text="지난 28일 동안 21만 번 봤어요. “요리 초보도 30분이면 끝나는 저녁 3가지”를 가장 많이 봤어요." />
      <Stats items={[['조회수', '21만 회', '그 전보다 2만 회 많아요'], ['시청 시간', '1만 9천 시간', '한 번에 평균 5분 26초'], ['지난 48시간 조회수', '1만 2천 회', '어제 저녁 8시에 가장 많았어요'], ['좋아요', '2,480개', '그 전보다 180개 많아요']]} />
      <Bars title="주마다 조회수" data={[['11/26~12/2', 52, '5.2만'], ['12/3~9', 56, '5.6만'], ['12/10~16', 54, '5.4만'], ['12/17~23', 48, '4.8만']]} />
      <div className="st-three">
        <Ratios title="영상을 찾아온 길" sub="조회수 · 지난 28일" rows={[['추천 영상', '49%'], ['검색', '28%'], ['내 채널', '14%'], ['재생목록', '9%']]} />
        <Ratios title="켜고 본 기능" sub="시청 비율 · 지난 28일" rows={[['자막만 켬', '34%'], ['음성 해설만 켬', '11%'], ['둘 다 켬', '7%'], ['둘 다 안 켬', '48%']]} />
        <Ratios title="많이 보는 때" sub="지난 28일" rows={[['저녁 8시~10시', '38%'], ['낮 12시~1시', '17%'], ['아침 7시~8시', '9%'], ['그 밖의 시간', '36%']]} />
        <Ratios title="시청자 수" sub="지난 28일" rows={[['모두', '4만 1천 명'], ['새로 온 사람', '2만 6천 명'], ['다시 온 사람', '1만 5천 명']]} />
        <Ratios title="어디까지 봤나" sub="영상 하나를 볼 때" rows={[['절반까지', '71%'], ['끝까지', '38%'], ['다시 봄', '12%']]} />
        <Ratios title="어떤 기기로 봤나" sub="시청 비율 · 지난 28일" rows={[['휴대폰', '64%'], ['컴퓨터', '27%'], ['텔레비전', '9%']]} />
      </div>
      <div className="st-filters">
        <Chips label="보기" shown options={SHOW} value={show} onChange={setShow} />
        <Chips label="순서" shown options={ORDER} value={order} onChange={setOrder} />
        <Find label="제목으로 찾기" value={find} onChange={setFind} />
      </div>
      <Box title={`영상과 클립 (모두 ${18}개)`}>
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr>{['제목', '종류', '조회수', '평균 본 시간', '좋아요', '자막 켬', '해설 켬'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">자세히</span></th></tr></thead>
            <tbody>
              {rows.map(([title, ...cells]) => (
                <tr key={title}>
                  <th scope="row" data-label="제목">{title}</th>
                  {cells.map((cell, at) => <td key={at} data-label={['종류', '조회수', '평균 본 시간', '좋아요', '자막 켬', '해설 켬'][at]}>{cell}</td>)}
                  <td><div className="st-cells"><button type="button" className="button st-outline" onClick={() => announce(`${title}: 조회수 ${cells[1]}, 평균 본 시간 ${cells[2]}`)}>자세히<span className="sr-only">: {title}</span></button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && <p className="st-hint">찾는 영상이 없어요.</p>}
        </div>
      </Box>
      <Pager total="3쪽" />
    </Page>
  )
}
