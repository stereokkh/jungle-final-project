import { useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { usePage } from '../a11y/usePage'
import { session } from '../data/session'
import BroadcastPage from '../pages/BroadcastPage'
import { assist, flipAssist } from './assist'
import HashtagInput from './HashtagInput'
import { copyText } from './Parts'
import { SAMPLE } from './sample'
import { Box, Chips, Page, SwitchRow, Thumb, useToggles } from './ui'

// 서버 없이 화면만 보는 모드에서 쓰는 예시 값
const SERVER = 'rtmp://live.audivia.example/live'
const KEY = 'sk-example-1a2b3c4d'
const VOICE = [['me', '나만 듣기'], ['out', '방송에도 내보내기']] as const

// 방송하기(Figma S2). 방송 전에 화면 · 송출 · 장비 · 방송 정보와 설정을 한 화면에서 확인한다.
// Figma와 다르게 둔 것(12/28 결정): [방송 시작] 버튼 대신 OBS에서 시작한다는 안내, AI 자막·해설 스위치 대신 자동으로 붙는다는 안내,
// 볼 수 있는 사람은 누구나(공개)로 고정. 카메라와 마이크도 OBS에서 바꾸므로 바꾸는 버튼을 두지 않는다
// 실제 방송하기는 서버와 이어진 BroadcastPage(#315)이다. 아래는 서버 없이 화면만 보는 모드에서 예시 계정으로 볼 때 나온다
export default function LivePrepPage() {
  const me = session.use()
  return SAMPLE && me && !me.token ? <SamplePrep /> : <BroadcastPage />
}

function SamplePrep() {
  const titleRef = usePage('방송하기')
  const help = assist.use()
  const [title, setTitle] = useState('함께 만드는 김장 2탄 — 질문 받아요')
  const [tags, setTags] = useState(['요리', '집밥', '초보요리'])
  const [kind, setKind] = useState('요리')
  const [voice, setVoice] = useState<(typeof VOICE)[number][0]>('me')
  const [obs, setObs] = useState(false)
  const [on, flip] = useToggles({ donate: true, short: true, chat: true, gift: true, sub: true })

  return (
    <Page title="방송하기" titleRef={titleRef}>
      <div className="st-live">
        <div>
          <div className="st-screen">
            <span className="st-screen-badge">연결됨 · 약 4초 늦음</span>
            방송 프로그램에서 받은 화면
          </div>
          <Box>
            <dl className="st-keyvalue">
              <dt>송출 주소</dt><dd>{SERVER}</dd>
              <dt>송출 키</dt><dd>••••••••••••</dd>
            </dl>
            <div className="st-row" style={{ marginTop: '0.75rem' }}>
              <button type="button" className="button st-outline" onClick={() => copyText(SERVER, '송출 주소')}>주소 복사</button>
              <button type="button" className="button st-outline" onClick={() => copyText(KEY, '송출 키')}>키 복사</button>
              <button type="button" className="button st-outline" onClick={() => announce('예시 화면이라 새 키는 만들지 않았습니다.')}>키 새로 만들기</button>
              <button type="button" className="button st-outline" onClick={() => setObs(true)}>OBS 연결 방법</button>
            </div>
            <p className="st-hint" style={{ marginTop: '0.5rem' }}>송출 키는 비밀번호처럼 다른 사람에게 보여 주지 않습니다.</p>
          </Box>
          <Box title="카메라와 마이크 확인">
            <div className="st-check"><div><b>카메라: 켜짐</b><p className="st-hint">화면이 잘 나오고 있어요</p></div></div>
            <div className="st-check">
              <div><b>마이크: 알맞아요</b><p className="st-hint">말소리가 들어가고 있어요</p></div>
              <div className="st-meter-row"><progress className="st-level" max={100} value={60} aria-label="마이크 소리 크기" /></div>
            </div>
            <p className="st-hint" style={{ marginTop: '0.75rem' }}>카메라와 마이크는 방송 프로그램(OBS)에서 바꿉니다.</p>
          </Box>
          <Box title="대표 그림">
            <div className="st-thumb-pick">
              <Thumb />
              <div>
                <p className="st-hint">목록에서 방송을 고를 때 보이는 그림이에요.</p>
                <div className="st-row" style={{ marginTop: '0.5rem' }}>
                  <button type="button" className="button st-outline" onClick={() => announce('그림 고르기는 영상 올리기 API가 생기면 연결합니다.')}>그림 고르기</button>
                  <button type="button" className="button st-outline" onClick={() => announce('그림 설명 쓰기 창은 아직 준비 중입니다.')}>그림 설명 쓰기</button>
                </div>
              </div>
            </div>
          </Box>
          <Box title="보조 기능 켜기" className="st-focus" sub={<>누구나 켤 수 있어요. 켜는 이유는 묻지 않습니다.<br /><b className="st-strong">이 설정은 이 기기에만 저장됩니다.</b></>}>
            <div className="st-switch-list">
              <SwitchRow title="시각 지원" hint="방송 중에 소리 안내 창을 열어요" checked={help.visual} onChange={() => flipAssist('visual')} />
              <SwitchRow title="청각 지원" hint="방송 중에 글자 알림 창을 열어요" checked={help.hearing} onChange={() => flipAssist('hearing')} />
              <SwitchRow title="상태를 소리로 알림" hint="켜짐, 끊김, 마이크 꺼짐을 소리로" checked={help.sound} onChange={() => flipAssist('sound')} />
              <SwitchRow title="상태를 큰 글자로 알림" hint="같은 내용을 화면에 크게" checked={help.bigText} onChange={() => flipAssist('bigText')} />
              <SwitchRow title="채팅 듣기" hint="채팅과 후원을 읽어 줌" checked={help.readChat} onChange={() => flipAssist('readChat')} />
              <SwitchRow title="단축키" hint="버튼마다 누를 키를 보여 줌" checked={help.keys} onChange={() => flipAssist('keys')} />
            </div>
          </Box>
        </div>

        <div>
          <label className="st-field">
            <span>방송 제목</span>
            <input className="st-input" value={title} maxLength={100} onChange={(event) => setTitle(event.target.value)} />
          </label>
          <HashtagInput tags={tags} onChange={setTags} />
          <div className="st-field">
            <label className="st-label" htmlFor="live-kind">분류</label>
            <div className="st-input-row">
              <input id="live-kind" className="st-input" value={kind} onChange={(event) => setKind(event.target.value)} />
              <button type="button" className="button st-outline" onClick={() => announce('분류 목록은 아직 준비 중입니다.')}>분류 고르기</button>
            </div>
          </div>
          <div className="st-field">
            <span className="st-label">볼 수 있는 사람</span>
            <p><b>누구나 (공개)</b> <span className="st-hint">비공개 방송은 아직 지원하지 않습니다.</span></p>
          </div>

          <h2 className="st-section-title">접근성 (시청자가 켠 지원에 맞춰 보여 줌)</h2>
          {/* 자막과 해설은 모든 방송에 자동으로 붙고, 켜고 끄는 것은 시청자가 정한다(12/21·12/28 결정). 그래서 스위치를 두지 않는다 */}
          <div className="st-callout st-gap">
            <p><b>AI 실시간 자막과 장면 해설은 자동으로 붙습니다.</b></p>
            <p className="st-hint">자막은 약 3초 늦게 나오고, 해설은 조용할 때 장면을 말로 알려 줍니다. 켜고 끄는 것은 시청자가 정합니다.</p>
          </div>

          <Box title="방송 설정" className="st-inner">
            <div className="st-switch-list">
              <SwitchRow title="후원 받기" hint="후원 메시지를 글로도 보여 줘요" checked={on.donate} onChange={() => flip('donate')} />
              <SwitchRow title="화면이 늦게 보이는 정도: 짧게 (약 4초)" hint="채팅과 화면의 시간 차이를 줄여요" checked={on.short} onChange={() => flip('short')} />
            </div>
          </Box>
          <Box title="채팅 듣기로 읽어 줄 것" sub="채팅 듣기를 켜면 아래에서 켠 것만 읽어 줘요." className="st-inner">
            <div className="st-switch-list">
              <SwitchRow title="채팅" checked={on.chat} onChange={() => flip('chat')} />
              <SwitchRow title="후원" checked={on.gift} onChange={() => flip('gift')} />
              <SwitchRow title="구독" checked={on.sub} onChange={() => flip('sub')} />
            </div>
          </Box>
          <Box title="읽어 주는 소리" className="st-inner">
            <Chips label="읽어 주는 소리" options={VOICE} value={voice} onChange={setVoice} />
            <div className="st-row" style={{ marginTop: '0.75rem' }}>
              <button type="button" className="button st-outline" onClick={() => announce(voice === 'me' ? '시험 결과: 나에게만 들렸어요.' : '시험 결과: 방송에도 나갔어요.')}>소리 시험하기</button>
              <span className="st-hint">시험 결과: {voice === 'me' ? '나에게만 들렸어요' : '방송에도 나갔어요'}</span>
            </div>
          </Box>
        </div>
      </div>

      <div className="st-ready">
        <div className="st-callout">
          <p><b>준비됐어요: 카메라 켜짐 · 마이크 알맞음 · 연결됨</b></p>
          <p className="st-hint">방송 프로그램(OBS)에서 [방송 시작]을 누르면 바로 공개되고, 팔로워와 구독자에게 방송 시작 알림이 가요.</p>
        </div>
        <div className="st-row">
          <Link to="/studio/live/rehearsal" className="button st-outline">리허설 먼저 하기</Link>
          <Link to="/studio/live/on" className="button primary">방송 중 화면 보기</Link>
        </div>
      </div>

      {obs && (
        <Modal title="방송 프로그램(OBS) 연결 방법" onClose={() => setObs(false)}>
          {(close) => (
            <>
              <ol className="st-help-steps">
                <li>컴퓨터에 OBS를 설치합니다. 무료이고 윈도우, 맥, 리눅스에서 쓸 수 있습니다.</li>
                <li>OBS의 [설정] → [방송]에서 서비스를 [사용자 지정]으로 고릅니다.</li>
                <li>[서버]와 [스트림 키] 칸에 이 화면의 송출 주소와 송출 키를 붙여 넣습니다.</li>
                <li>[출력]에서 출력 방식을 [고급]으로 바꾸고, 키프레임 간격 2초, 비트레이트 4,000Kbps 이하로 정합니다.</li>
                <li>[비디오]에서 출력 해상도를 1280x720으로 정하고 [확인]을 누릅니다. 아직 공개되지 않습니다.</li>
                <li>화면과 소리를 확인한 뒤 [방송 시작]을 누릅니다. <b>누르면 바로 공개됩니다.</b></li>
              </ol>
              <button type="button" className="button primary" onClick={close}>확인</button>
            </>
          )}
        </Modal>
      )}
    </Page>
  )
}
