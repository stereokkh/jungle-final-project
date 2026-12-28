import { useState } from 'react'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import Switch from '../a11y/Switch'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'

const CATEGORIES = ['요리', '게임', '음악', '여행', '연예·일상', '교육', '스포츠', '뉴스', '다큐', '드라마', '기타']
const CHAT = [['all', '모두'], ['sub', '구독자만'], ['off', '채팅 끄기']] as const

// 방송 API와 방송마다 다른 송출 키(#126)가 아직 없어서 예시 값을 보여 준다. 생기면 서버 값으로 바꾼다.
const SERVER = 'rtmp://live.audivia.example/live'
const KEY = 'sk-example-1a2b3c4d'

// 방송하기의 "시작 전" 화면. 방송은 OBS에서 시작하면 바로 공개되므로(#170, 혜성 제안)
// 이 화면에는 시작 버튼이 없고, 그 사실을 제목 바로 다음에 읽히게 안내한다.
export default function LivePrepPage() {
  const titleRef = usePage('방송하기')
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('기타')
  const [captions, setCaptions] = useState(true)
  const [replay, setReplay] = useState(true)
  const [chat, setChat] = useState<(typeof CHAT)[number][0]>('all')
  const [showKey, setShowKey] = useState(false)
  const [help, setHelp] = useState(false)
  const [touched, setTouched] = useState(false) // 한 번 쓰다 나간 뒤에만 비어 있다고 알린다
  const empty = title.trim() === ''
  const invalid = touched && empty

  async function copy(value: string, name: string) {
    try {
      await navigator.clipboard.writeText(value)
      announce(`${name}를 복사했습니다.`)
    } catch {
      announce('복사하지 못했습니다. 칸을 눌러 직접 골라서 복사해 주세요.')
    }
  }

  return (
    <div className="studio-page">
      <div className="studio-title">
        <h1 ref={titleRef} tabIndex={-1} aria-describedby="live-now">방송하기</h1>
        <span className="tag">시작 전</span>
      </div>

      <div className="studio-columns">
        <div>
          <section className="panel" aria-labelledby="how-title">
            <h2 id="how-title">방송 시작하는 방법</h2>
            <div className="notice-box" id="live-now">
              <Icon name="flag" />
              <p><b>방송 프로그램(OBS)에서 [방송 시작]을 누르면 바로 공개됩니다.</b>누른 뒤에 미리 보거나 취소하는 단계는 없습니다. 화면과 소리를 먼저 확인해 주세요.</p>
            </div>
            <ol className="steps">
              <li><b>이 화면에서 제목과 방송 설정을 확인합니다</b>
                <p className="hint">{empty ? '제목이 비어 있습니다. 비어 있어도 OBS에서 시작하면 공개됩니다.' : '제목을 정했습니다.'}</p></li>
              <li><b>OBS에서 화면과 소리를 확인합니다</b>
                <p className="hint">OBS 가운데 보이는 화면이 시청자에게 나갑니다. 말할 때 오디오 막대가 움직이면 소리가 들어오는 것입니다.</p></li>
              <li><b>OBS에서 [방송 시작]을 누릅니다</b><p className="hint">이때부터 공개 방송입니다.</p></li>
              <li><b>곧 시청자에게 보입니다</b>
                <p className="hint">20초 넘게 걸립니다(시험에서 약 29초). 그동안 이 화면이 그대로여도 방송은 이미 나가고 있습니다.</p></li>
            </ol>
          </section>

          <section className="panel" aria-labelledby="info-title">
            <h2 id="info-title">방송 정보</h2>
            <label className="field-label" htmlFor="live-title">제목 (필수)</label>
            <input id="live-title" className="field" value={title} maxLength={100} onChange={(event) => setTitle(event.target.value)}
              onBlur={() => setTouched(true)} aria-invalid={invalid} aria-describedby="live-title-count" />
            <p className="hint" id="live-title-count">{invalid ? '제목을 입력해 주세요. ' : ''}{title.length}/100</p>
            <label className="field-label" htmlFor="live-category">분류</label>
            <select id="live-category" className="field" value={category} onChange={(event) => setCategory(event.target.value)}>
              {CATEGORIES.map((name) => <option key={name}>{name}</option>)}
            </select>
            <p className="field-label">볼 수 있는 사람</p>
            <p>누구나 (공개) <span className="hint">비공개 방송은 아직 지원하지 않습니다.</span></p>
          </section>
        </div>

        <div>
          <section className="panel" aria-labelledby="obs-title">
            <h2 id="obs-title">방송 프로그램(OBS) 연결하기</h2>
            <p className="hint">OBS는 내 화면과 소리를 Audivia로 보내는 무료 프로그램입니다. 컴퓨터에 설치해서 씁니다. 아래 값은 예시입니다.</p>
            <ol className="steps">
              <li>
                <label className="field-label" htmlFor="live-server">서버 주소 붙여 넣기</label>
                <div className="copy-row">
                  <input id="live-server" className="field" readOnly value={SERVER} />
                  <button type="button" className="button" onClick={() => copy(SERVER, '서버 주소')}>복사</button>
                </div>
              </li>
              <li>
                <label className="field-label" htmlFor="live-key">스트림 키 붙여 넣기</label>
                <div className="copy-row">
                  <input id="live-key" className="field" readOnly type={showKey ? 'text' : 'password'} value={KEY} autoComplete="off" aria-describedby="key-hint" />
                  <button type="button" className="icon-button" aria-label="스트림 키 보기" aria-pressed={showKey} onClick={() => setShowKey(!showKey)}>
                    <Icon name="eye" />
                  </button>
                  <button type="button" className="button" onClick={() => copy(KEY, '스트림 키')}>복사</button>
                </div>
                <p className="hint" id="key-hint">다른 사람이 알면 내 채널로 방송할 수 있습니다. 방송 화면에 보이지 않게 해 주세요.</p>
              </li>
              <li><b>키프레임 간격을 2초로 바꾸기</b>
                <p className="hint">OBS의 [설정] → [출력]에서 출력 방식을 [고급]으로 바꾸면 [방송]에 나옵니다. 2초로 맞추면 시청자가 더 빨리 봅니다.</p></li>
            </ol>
            <button type="button" className="button outline" onClick={() => setHelp(true)}>OBS 연결 방법 보기</button>
          </section>

          <section className="panel" aria-labelledby="set-title">
            <h2 id="set-title">방송 설정</h2>
            <div className="setting-row">
              <div><b>실시간 자막(CC)</b><p className="hint">말하는 내용을 글자로 보여 줍니다.</p></div>
              <Switch label="실시간 자막(CC)" checked={captions} onChange={() => setCaptions(!captions)} />
            </div>
            <div className="setting-row">
              <div><b>실시간 해설(AD)</b><p className="hint">화면을 말로 설명합니다. 라이브 해설 방식은 팀에서 정하고 있습니다.</p></div>
              <span className="tag">준비 중</span>
            </div>
            <div className="setting-row">
              <div><b>다시보기로 남기기</b><p className="hint">방송이 끝나면 다시 볼 수 있게 저장합니다.</p></div>
              <Switch label="다시보기로 남기기" checked={replay} onChange={() => setReplay(!replay)} />
            </div>
            <label className="field-label" htmlFor="live-chat">채팅할 수 있는 사람</label>
            <select id="live-chat" className="field" value={chat} onChange={(event) => setChat(event.target.value as typeof chat)}>
              {CHAT.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
          </section>
        </div>
      </div>

      {help && (
        <Modal title="방송 프로그램(OBS) 연결 방법" onClose={() => setHelp(false)}>
          {(close) => (
            <>
              <ol className="steps">
                <li>컴퓨터에 OBS를 설치합니다. 무료이고 윈도우, 맥, 리눅스에서 쓸 수 있습니다.</li>
                <li>OBS의 [설정] → [방송]에서 서비스를 [사용자 지정]으로 고릅니다.</li>
                <li>[서버]와 [스트림 키] 칸에 이 화면의 값을 붙여 넣습니다.</li>
                <li>[출력]에서 출력 방식을 [고급]으로 바꾸고, 키프레임 간격 2초, 비트레이트 4,000Kbps 이하로 정합니다.</li>
                <li>[비디오]에서 출력 해상도를 1280x720으로 정하고 [확인]을 누릅니다. 아직 공개되지 않습니다.</li>
                <li>화면과 소리를 확인한 뒤 [방송 시작]을 누릅니다. <b>누르면 바로 공개됩니다.</b></li>
              </ol>
              <button type="button" className="button primary" onClick={close}>확인</button>
            </>
          )}
        </Modal>
      )}
    </div>
  )
}
