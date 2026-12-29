import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { StudioTitle } from './Parts'
import { type ChatLine, LIVE_CHAT, LIVE_NEWS } from './sample'

const START = 72 * 60 + 30 // 예시: 방송을 시작한 지 1시간 12분 30초
const clock = (seconds: number) => [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60].map((n) => String(n).padStart(2, '0')).join(':')

// 방송 중(Figma v0.7). 방송 상태 · 소식(후원, 구독) · 채팅 세 칸이다.
// 방송은 OBS에서 끝내므로 이 화면에는 끝내기 버튼을 두지 않는다(#170). 송출 신호 API가 없어 예시 값이다.
export default function LiveOnPage() {
  const titleRef = usePage('방송 중')
  const [seconds, setSeconds] = useState(START)
  const [chat, setChat] = useState<ChatLine[]>(LIVE_CHAT)
  const [text, setText] = useState('')
  useEffect(() => {
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [])

  function send(event: React.FormEvent) {
    event.preventDefault()
    const message = text.trim()
    if (!message) return
    setChat((old) => [...old, { id: `me${old.length}`, name: '나 (방송인)', text: message, me: true }])
    setText('')
    announce('채팅을 보냈습니다.')
  }

  return (
    <div className="studio-page">
      <StudioTitle title="방송 중" titleRef={titleRef} tag="공개" describedBy="live-end">
        <Link to="/studio/live" className="button outline">방송 정보 보기</Link>
      </StudioTitle>
      <p className="studio-sub" id="live-end">겨울 국 끓이기, 같이 만들어요 · 방송을 끝내려면 OBS에서 [방송 중단]을 누릅니다.</p>

      <div className="live-columns">
        <section className="panel" aria-labelledby="status-title">
          <h2 id="status-title">방송 상태</h2>
          <dl className="stats one">
            <div><dt>방송한 시간</dt><dd><span className="live-dot" aria-hidden="true" /><time>{clock(seconds)}</time></dd></div>
            <div><dt>지금 시청자</dt><dd>86명</dd></div>
            <div><dt>최고 시청자</dt><dd>142명</dd></div>
            <div><dt>신호</dt><dd><span className="state state-ready"><Icon name="check" /><span>좋음</span></span></dd><dd className="hint">4,000Kbps · 1280x720</dd></div>
            <div><dt>시청자에게 보이기까지</dt><dd>약 29초</dd></div>
            <div><dt>자막을 켜고 보는 사람</dt><dd>21명</dd></div>
          </dl>
        </section>

        <section className="panel" aria-labelledby="news-title">
          <h2 id="news-title">소식</h2>
          <ul className="row-list">
            {LIVE_NEWS.map((item) => (
              <li key={item.id}>
                <p className="row-title"><Icon name={item.kind === '후원' ? 'gift' : 'person'} />{item.text}</p>
                {item.message && <p>{item.message}</p>}
                <p className="hint">{item.when}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel chat-panel" aria-labelledby="chat-title">
          <h2 id="chat-title">채팅</h2>
          <ol className="chat-list">
            {chat.map((line) => (
              <li key={line.id} className={line.me ? 'me' : undefined}><b>{line.name}</b> {line.text}</li>
            ))}
          </ol>
          <form className="copy-row chat-form" onSubmit={send}>
            <label className="sr-only" htmlFor="host-chat">방송인으로 채팅 보내기</label>
            <input id="host-chat" className="field" value={text} maxLength={200} placeholder="채팅 쓰기" onChange={(event) => setText(event.target.value)} />
            <button type="submit" className="button"><Icon name="send" />보내기</button>
          </form>
          <p className="hint">채팅할 수 있는 사람: 모두</p>
        </section>
      </div>
    </div>
  )
}
