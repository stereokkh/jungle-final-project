import { useState } from 'react'
import { announce } from '../a11y/announce'
import { speak } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import { Bars, Box, Chips, Listen, Page, Ratios, Stats } from './ui'

export const PERIODS = [['7', '7일'], ['28', '28일'], ['90', '90일'], ['pick', '기간 고르기']] as const
// 지난 방송. [제목, 날짜, 방송 시간, 가장 많을 때, 평균, 채팅, 새 팔로워, 후원, 평균 본 시간]
const LIVES = [
  ['겨울 국 끓이기', '12/22', '1시간 52분', '1,240명', '860명', '2,310개', '74명', '156,000원', '28분'],
  ['함께 만드는 김장', '12/20', '2시간 10분', '1,024명', '740명', '1,980개', '61명', '128,000원', '26분'],
  ['퇴근길 질문', '12/19', '1시간 30분', '900명', '650명', '1,120개', '38명', '286,000원', '22분'],
  ['반찬 라이브', '12/17', '1시간 45분', '760명', '590명', '940개', '33명', '264,000원', '21분'],
  ['두부 요리 모음', '12/9', '2시간 5분', '820명', '640명', '1,050개', '42명', '238,000원', '23분'],
  ['첫눈 오는 날 찌개', '12/5', '1시간 58분', '690명', '600명', '870개', '29명', '212,000원', '20분'],
]
const HOURS: [string, number, string][] = [['18:50 시작', 360, '360명'], ['19:00', 650, '650명'], ['19:20', 800, '800명'], ['19:40', 920, '920명'], ['20:00', 1130, '1,130명'], ['20:20', 1240, '1,240명'], ['20:40', 900, '900명']]
const INSIGHT = '채팅이 가장 많았던 때는 저녁 8시 20분, 국 간을 맞추던 장면이에요. 20분 뒤에는 시청자가 340명 줄었어요. 정리하는 장면이 시작된 때예요.'

// 라이브 분석(Figma S13). 방송마다 얼마나, 언제, 어떻게 봤는지 본다
export default function LiveStatsPage() {
  const titleRef = usePage('라이브 분석')
  const [period, setPeriod] = useState<(typeof PERIODS)[number][0]>('28')
  const [open, setOpen] = useState(0) // 자세히 펼친 방송
  return (
    <Page title="라이브 분석" titleRef={titleRef} sub="방송마다 얼마나, 언제, 어떻게 봤는지 봐요.">
      <div className="st-filters"><Chips label="기간" options={PERIODS} value={period} onChange={(value) => { setPeriod(value); if (value === 'pick') announce('기간 고르기는 아직 준비 중입니다.') }} /></div>
      <Listen text="지난 28일 동안 6번 방송했어요. 가장 많을 때는 1,240명, 평균 680명이 봤어요." />
      <Stats items={[['방송 횟수', '6번', '그 전보다 1번 많아요'], ['방송한 시간', '11시간 20분', '한 번에 평균 1시간 53분'], ['가장 많을 때 시청자', '1,240명', '12월 22일 저녁 8시 20분'], ['평균 시청자', '680명', '그 전보다 70명 많아요']]} />
      <Bars title="방송마다 가장 많을 때 시청자" data={[['12/5', 690, '690명'], ['12/9', 820, '820명'], ['12/17', 760, '760명'], ['12/19', 900, '900명'], ['12/20', 1024, '1,024명'], ['12/22', 1240, '1,240명']]} />
      <div className="st-three">
        <Ratios title="방송을 찾아온 길" sub="시청자 · 지난 28일" rows={[['방송 시작 알림', '46%'], ['추천 방송', '30%'], ['검색', '15%'], ['내 채널', '9%']]} />
        <Ratios title="시청자 종류" sub="지난 28일" rows={[['구독자', '52%'], ['팔로우만 한 사람', '25%'], ['전에 본 사람', '12%'], ['처음 온 사람', '11%']]} />
        <Ratios title="켜고 본 기능" sub="시청 비율 · 지난 28일" rows={[['자막만 켬', '38%'], ['장면 해설만 켬', '11%'], ['둘 다 켬', '6%'], ['둘 다 안 켬', '45%']]} />
      </div>
      <Box title="지난 방송">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr>{['제목', '날짜', '방송 시간', '가장 많을 때', '평균', '채팅', '새 팔로워', '후원', '평균 본 시간'].map((name) => <th key={name} scope="col">{name}</th>)}<th scope="col"><span className="sr-only">자세히</span></th></tr></thead>
            <tbody>
              {LIVES.map(([title, ...cells], index) => (
                <tr key={title}>
                  <th scope="row" data-label="제목">{title}</th>
                  {cells.map((cell, at) => <td key={at} data-label={['날짜', '방송 시간', '가장 많을 때', '평균', '채팅', '새 팔로워', '후원', '평균 본 시간'][at]}>{cell}</td>)}
                  <td><div className="st-cells">
                    <button type="button" className={open === index ? 'button primary' : 'button st-outline'} aria-expanded={open === index} onClick={() => setOpen(open === index ? -1 : index)}>{open === index ? '접기' : '자세히'}<span className="sr-only">: {title}</span></button>
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Box>
      {open >= 0 && (
        <>
          <Bars title={`자세히 · ${LIVES[open][0]} (${LIVES[open][1]}) · 시간마다 시청자`} data={HOURS} />
          <div className="st-listen">
            <div className="st-grow"><p>{INSIGHT}</p><p className="st-hint">새 팔로워 74명, 새 구독자 52명, 만든 클립 2개</p></div>
            <button type="button" className="button st-outline" onClick={() => announce('그 장면 보기는 다시보기가 연결되면 열립니다.')}>그 장면 보기</button>
            <button type="button" className="button primary" onClick={() => speak(INSIGHT)}>듣기</button>
          </div>
        </>
      )}
    </Page>
  )
}
