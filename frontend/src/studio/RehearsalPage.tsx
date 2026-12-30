import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import { speak } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import { Box, Page } from './ui'

// 방송 전 점검. [이름, 결과, 버튼, 확인이 필요한지]
const CHECKS: [string, string, string, boolean?][] = [
  ['카메라', '좋음 · 화면이 나와요', '다시 확인'],
  ['마이크', '확인 필요 · 소리가 작아요', '다시 확인', true],
  ['연결', '좋음 · 끊김 없음', '다시 확인'],
  ['자막', '좋음 · 약 3초 늦게 나와요', '다시 확인'],
  ['읽어 주는 소리', '좋음 · 나에게만 들려요', '다시 확인'],
  ['AI 장면 해설', '좋음 · 최근 해설 12초 전', '다시 확인'],
]
const PAST: [string, string, string, string][] = [
  ['12월 22일 18:40', '6분', '모두 좋음', '있음 · 12월 29일에 지워짐'],
  ['12월 20일 19:50', '4분', '마이크 소리가 작았음', '없음'],
  ['12월 19일 19:10', '3분', '모두 좋음', '없음'],
]
const SUMMARY = '6개 중 5개가 좋아요. 마이크만 확인해 주세요.'

// 리허설 방송 하기(Figma S11). 시청자에게 보이지 않게 방송을 미리 해 본다.
// Figma와 다르게 둔 것: 마이크는 방송 프로그램(OBS)에서 켜고 끄므로(12/28 결정) [마이크 끄기] 버튼을 두지 않는다.
// 시작하기 전에는 [리허설 시작]만 보이고(Figma 부록), 점검 결과와 연습용 채팅은 시작한 뒤에 나온다
export default function RehearsalPage() {
  const titleRef = usePage('리허설 방송 하기')
  const [seconds, setSeconds] = useState(0)
  const [recording, setRecording] = useState(false)
  const [started, setStarted] = useState(false)
  useEffect(() => {
    if (!started) return
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [started])
  // 누른 버튼이 사라지므로 초점을 제목으로 옮긴다
  const turn = (on: boolean) => {
    setStarted(on)
    setSeconds(0)
    setRecording(false)
    titleRef.current?.focus()
    announce(on ? '리허설을 시작했습니다. 시청자에게는 보이지 않습니다.' : '리허설을 끝냈습니다.')
  }

  return (
    <Page title="리허설 방송 하기" titleRef={titleRef} sub="시청자에게 보이지 않게 방송을 미리 해 봐요." actions={!started ? <button key="start" type="button" className="button primary" onClick={() => turn(true)}>리허설 시작</button> : (
      <>
        <Link to="/studio/live" className="button primary">방송하기로 가기</Link>
        <button type="button" className="button st-outline" onClick={() => turn(false)}>리허설 끝내기</button>
      </>
    )}>
      {!started && (
        <div className="st-onair-grid">
          <div className="st-screen">리허설을 시작하면 내 화면이 여기에 나와요 · 나만 보여요</div>
          <Box title="리허설에서 하는 일">
            <ul className="st-lines" role="list">
              <li className="st-line"><div className="st-grow"><b>방송 전 점검</b><p className="st-hint">카메라, 마이크, 연결, 자막, 읽어 주는 소리, 장면 해설을 확인해요</p></div></li>
              <li className="st-line"><div className="st-grow"><b>연습용 채팅과 후원</b><p className="st-hint">채팅 듣기와 활동 제한을 미리 눌러 볼 수 있어요</p></div></li>
            </ul>
            <p className="st-hint" style={{ marginTop: '0.875rem' }}>시청자 화면에는 나오지 않고, 알림도 가지 않아요.</p>
          </Box>
        </div>
      )}
      {started && (
        <>
          <div className="st-onair-grid">
            <div>
              <div className="st-screen">
                <p className="st-screen-desc">장면 해설: 방송인이 앞치마를 두르고 웃고 있습니다.</p>
                리허설 화면 · 나만 보여요
                <p className="st-screen-caption"><span>[나]</span>안녕하세요, 오늘은 김장을 해 볼게요</p>
              </div>
              <Box title={`리허설 중 · ${Math.floor(seconds / 60)}분 ${seconds % 60}초 지남`} sub="시청자 화면에는 나오지 않고, 알림도 가지 않아요.">
                <div className="st-row">
                  <button type="button" className="button st-outline" onClick={() => announce('화면은 방송 프로그램(OBS)에서 바꿉니다.')}>화면 바꾸기</button>
                  <button type="button" className="button st-outline" aria-pressed={recording} onClick={() => { setRecording(!recording); announce(recording ? '녹화를 멈췄습니다.' : '리허설을 녹화합니다. 7일 뒤에 지워집니다.') }}>리허설 녹화하기</button>
                </div>
                <p className="st-hint" style={{ margin: '0.75rem 0' }}>{recording ? '지금 녹화하고 있어요. 녹화는 7일 뒤에 지워져요.' : '지금은 녹화하지 않아요.'} [방송하기로 가기]를 누르면 리허설이 끝나요.</p>
                <div className="st-line">
                  <span className="st-hint">마이크 소리 크기: 조금 작아요</span>
                  <div className="st-meter-row st-grow"><progress className="st-level" max={100} value={30} aria-label="마이크 소리 크기" /></div>
                  <button type="button" className="button st-outline" onClick={() => announce('마이크 소리 크기: 조금 작아요.')}>다시 확인<span className="sr-only">: 마이크 소리</span></button>
                </div>
              </Box>
            </div>
            <Box title="방송 전 점검">
              <ul className="st-lines" role="list">
                {CHECKS.map(([name, result, button, warn]) => (
                  <li key={name} className={warn ? 'st-line warn' : 'st-line'}>
                    <div className="st-grow"><b>{name}</b><p className="st-hint">{result}</p></div>
                    <button type="button" className="button st-outline" onClick={() => announce(`${name}: ${result}`)}>{button}<span className="sr-only">: {name}</span></button>
                  </li>
                ))}
              </ul>
              <p style={{ margin: '0.875rem 0' }}><b>{SUMMARY}</b></p>
              <button type="button" className="button primary" onClick={() => speak(`${SUMMARY} ${CHECKS.map(([name, result]) => `${name}, ${result}`).join('. ')}`)}>점검 결과 한 번에 듣기</button>
            </Box>
          </div>
          <Box title="연습용 채팅과 후원" className="st-focus" sub="채팅 듣기와 활동 제한을 미리 눌러 볼 수 있어요. 실제 시청자가 아닙니다.">
            <div className="st-two" style={{ marginBottom: '0.75rem' }}>
              <div className="st-line"><div className="st-grow"><span className="st-meta">연습1</span>안녕하세요, 잘 들려요?</div><button type="button" className="button st-danger" onClick={() => announce('연습: 연습1님을 10분 동안 제한했어요.')}>활동 제한</button></div>
              <div className="st-line"><div className="st-grow"><span className="st-meta">연습2</span>후원 1,000원 · 연습 후원이에요</div><button type="button" className="button st-danger" onClick={() => announce('연습: 연습2님을 10분 동안 제한했어요.')}>활동 제한</button></div>
            </div>
            <div className="st-row">
              <button type="button" className="button st-outline" onClick={() => announce('연습 채팅을 보냈습니다.')}>연습 채팅 보내기</button>
              <button type="button" className="button st-outline" onClick={() => announce('연습 후원을 보냈습니다.')}>연습 후원 보내기</button>
              <button type="button" className="button st-outline" onClick={() => speak('연습1. 안녕하세요, 잘 들려요?')}>채팅 듣기 시험</button>
            </div>
          </Box>
        </>
      )}
      <Box title="지난 리허설">
        <table className="st-table">
          <thead><tr><th scope="col">날짜</th><th scope="col">길이</th><th scope="col">점검 결과</th><th scope="col">녹화</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
          <tbody>
            {PAST.map(([date, length, result, record]) => (
              <tr key={date}>
                <th scope="row" data-label="날짜">{date}</th><td data-label="길이">{length}</td><td data-label="점검 결과">{result}</td><td data-label="녹화">{record}</td>
                <td><div className="st-cells">{record.startsWith('있음') && <button type="button" className="button st-outline" onClick={() => announce('녹화는 아직 재생할 수 없습니다.')}>다시 보기<span className="sr-only">: {date}</span></button>}</div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Box>
    </Page>
  )
}
