import { useEffect, useRef, useState } from 'react'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { speak } from '../a11y/speech'
import { usePage } from '../a11y/usePage'
import AssistDialog from './AssistDialog'
import { assist, flipAssist, KeyHint, shortcut } from './assist'
import StreamDoneDialog from './StreamDoneDialog'
import { STUDIO_SAMPLE } from './studioApi'
import { ExampleNote } from './ui'

// 예시 자료. 송출 신호·채팅 API가 생기면 서버 값으로 바꾼다
interface Chat { id: string; name: string; text: string; gift?: boolean }
const CHATS: Chat[] = [
  { id: 'c1', name: '시청자1', text: '양념 비율 알려 주세요' },
  { id: 'c4', name: '시청자4', text: '후원 5,000원 · 오늘도 잘 봤어요!', gift: true },
  { id: 'c7', name: '시청자7', text: '자막 잘 보여요' },
  { id: 'c9', name: '시청자9', text: '(같은 광고 글을 계속 올림)' },
  { id: 'c2', name: '시청자2', text: '배추는 몇 포기예요?' },
]
const NEWS: [string, string][] = [['방금', '시청자4님이 5,000원을 후원했어요'], ['1분 전', '밝은하루님이 구독을 시작했어요'], ['3분 전', '시청자가 1,000명을 넘었어요']]
const QUESTIONS = [
  { id: 'q1', who: '시청자1 · 5분 전', text: '양념 비율 알려 주세요' },
  { id: 'q2', who: '시청자2 · 3분 전', text: '배추는 몇 포기예요?' },
  { id: 'q6', who: '시청자6 · 1분 전', text: '다시보기도 올라오나요?' },
]
const READY = ['간장 2, 고춧가루 3 비율이에요', '방송이 끝나면 다시보기로 올려요', '질문 고마워요! 조금 뒤에 답할게요']
const START = 32 * 60 + 14 // 예시: 방송을 시작한 지 32분 14초
const PERIODS = [['10분', 10], ['하루', 1440], ['풀어 줄 때까지', 0]] as const
// 활동 제한이 풀리는 시각(Figma S5-2 「16:14까지」). 날이 바뀌면 「내일」을 붙이고, 직접 풀어 줄 때까지면 시각이 없다
function restrictedText(period: string) {
  const minutes = PERIODS.find(([name]) => name === period)?.[1]
  if (!minutes) return `${period} 채팅을 쓸 수 없어요.`
  const end = new Date(Date.now() + minutes * 60_000)
  const time = `${String(end.getHours()).padStart(2, '0')}:${String(end.getMinutes()).padStart(2, '0')}`
  return `${period} 동안 채팅을 쓸 수 없어요. (${end.getDate() === new Date().getDate() ? '' : '내일 '}${time}까지)`
}
const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

// 방송 중(Figma S3-1). 시각 지원을 켜면 소리 안내 창(S3-2), 청각 지원을 켜면 글자 알림 창(S3-3)이 화면 위쪽에 열린다.
// 리모컨(S4)과 활동 제한 확인 창(S5)도 여기서 연다.
// Figma와 다르게 둔 것(12/28 결정): 마이크와 방송 끝내기는 방송 프로그램(OBS)에서 하므로 [마이크 끄기], [방송 끝내기] 버튼이 없다
export default function LiveOnPage() {
  const titleRef = usePage('방송 중')
  const help = assist.use()
  const [seconds, setSeconds] = useState(START)
  const [chats, setChats] = useState(CHATS)
  const [paused, setPaused] = useState(false)
  const [text, setText] = useState('')
  const [later, setLater] = useState(['q2'])
  const [dialog, setDialog] = useState<null | 'assist' | 'remote' | 'done' | { restrict: Chat } | { restricted: Chat; period: string; text: string }>(null)
  const [rate, setRate] = useState(1.5)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [])

  const now = '방송 중 · 연결 좋음 · 마이크 켜짐'
  const toggleChat = () => { setPaused(!paused); announce(paused ? '채팅을 다시 열었습니다.' : '채팅을 멈췄습니다.') }
  const toggleRead = () => { flipAssist('readChat'); announce(help.readChat ? '채팅 듣기를 껐습니다.' : '채팅 듣기를 켰습니다.') }
  const sayNow = () => speak(`${now}. 시청자 1,024명. ${clock(seconds)} 지남.`)
  const changeRate = (step: number) => {
    const next = Math.min(3, Math.max(0.5, rate + step))
    setRate(next)
    announce(`읽는 속도 ${next}배`)
  }
  const checkNotice = () => announce('알림을 확인했습니다.')
  const pastNotices = () => announce('지난 알림은 알림 화면에서 볼 수 있습니다.')
  const showLater = (id: string) => {
    if (later.includes(id)) return announce('이미 “곧 답할게요”를 보여 주고 있습니다.')
    setLater([...later, id])
    announce('시청자에게 “곧 답할게요”를 보여 줍니다.')
  }
  const top = chats.find((chat) => chat.name !== '방송인') // 맨 위 채팅. [활동 제한] 단축키가 적용된다
  // 단축키(설정에서 [단축키]를 켰을 때). 글자를 쓰는 중에는 Alt 조합만 받는다.
  // 맥에서는 Alt와 함께 누르면 다른 글자가 들어오므로 글자(key)가 아니라 자판의 자리(code)로 본다
  useEffect(() => {
    if (!help.keys) return
    const keydown = (event: KeyboardEvent) => {
      if (!event.altKey) return
      const run: Record<string, () => void> = {
        Digit2: toggleChat, Digit4: toggleRead,
        ...(help.visual && { KeyH: sayNow, Digit5: () => changeRate(-0.25), Digit6: () => changeRate(0.25) }),
        ...(help.hearing && { Digit1: checkNotice, Digit3: pastNotices }),
        // 창이 열려 있을 때는 다른 창을 겹쳐 열지 않는다
        ...(!dialog && { Digit7: () => { if (top) setDialog({ restrict: top }) }, Digit8: () => setDialog('remote'), Digit9: () => setDialog('assist'), Digit0: () => showLater(QUESTIONS[0].id) }),
      }
      if (run[event.code]) { event.preventDefault(); run[event.code]() }
    }
    addEventListener('keydown', keydown)
    return () => removeEventListener('keydown', keydown)
  })

  function send(event: React.FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    setChats((old) => [...old, { id: `me${old.length}`, name: '방송인', text: text.trim() }])
    setText('')
    announce('답변을 보냈습니다. 시청자에게 “방송인” 표시로 보입니다.')
  }
  const state = `시각 지원: ${help.visual ? '켜짐' : '꺼짐'} · 청각 지원: ${help.hearing ? '켜짐' : '꺼짐'}`

  return (
    <div className="st-page">
      <div className="st-onair">
        <h1 ref={titleRef} tabIndex={-1} aria-describedby={STUDIO_SAMPLE ? undefined : 'onair-example'}><span className="st-live-mark">LIVE</span><span>함께 만드는 김장 — 질문 받아요 · <time>{clock(seconds)}</time> 진행 중</span></h1>
        <p className="st-hint">방송을 끝내려면 OBS에서 [방송 중단]을 누릅니다.{STUDIO_SAMPLE && <> <button type="button" className="button st-outline" onClick={() => setDialog('done')}>방송이 끝났을 때 보기</button></>}</p>
      </div>
      <ExampleNote id="onair-example" />
      <div className="st-toolbar">
        <button type="button" className="button st-outline" aria-keyshortcuts={shortcut('remote')} onClick={() => setDialog('remote')}>리모컨 열기<KeyHint k="remote" /></button>
        <span className="st-state">{state}</span>
        <button type="button" className={help.visual || help.hearing ? 'button st-outline' : 'button primary'} aria-keyshortcuts={shortcut('assist')} onClick={() => setDialog('assist')}>접근성 창 열기<KeyHint k="assist" /></button>
      </div>

      {help.visual && (
        <section className="st-panel-help" aria-label="소리 안내 창">
          <div>
            <p className="st-panel-label">소리 안내 창 · 시각 지원 켜짐</p>
            <p className="st-big">{now}</p>
            <p className="st-hint">상태가 바뀌면 소리로 바로 알려 줍니다. 글자도 크게 보여 줍니다.</p>
            <div className="st-row" style={{ marginTop: '0.75rem' }}>
              <button type="button" className="button primary" aria-keyshortcuts={shortcut('now')} onClick={sayNow}>지금 상황 다시 듣기<KeyHint k="now" /></button>
            </div>
          </div>
          <div>
            <p className="st-mid">채팅 듣기: {help.readChat ? '켜짐' : '꺼짐'} · 속도 {rate}배</p>
            <p>{help.readChat ? '지금 읽는 중: 시청자1 “양념 비율 알려 주세요”' : '[듣기 켜기]를 누르면 채팅과 후원을 읽어 줘요.'}</p>
            <p className="st-hint">듣는 알림: 채팅, 후원, 구독 · 몰리면 묶어서 읽음</p>
            <p className="st-hint">소리: 나만 듣기 (방송에는 나가지 않음)</p>
            <div className="st-row" style={{ marginTop: '0.75rem' }}>
              <button type="button" className="button st-outline" aria-keyshortcuts={shortcut('readChat')} onClick={toggleRead}>{help.readChat ? '듣기 끄기' : '듣기 켜기'}<KeyHint k="readChat" /></button>
              <button type="button" className="button" aria-keyshortcuts={shortcut('slower')} onClick={() => changeRate(-0.25)}>느리게<KeyHint k="slower" /></button>
              <button type="button" className="button" aria-keyshortcuts={shortcut('faster')} onClick={() => changeRate(0.25)}>빠르게<KeyHint k="faster" /></button>
            </div>
          </div>
        </section>
      )}
      {help.hearing && (
        <section className="st-panel-help" aria-label="글자 알림 창">
          <div>
            <p className="st-panel-label">글자 알림 창 · 청각 지원 켜짐</p>
            <p className="st-big">{now}</p>
            <div className="st-check"><b>마이크 소리</b><div className="st-meter-row"><progress className="st-level" max={100} value={60} aria-label="마이크 소리 크기" /></div><b>알맞아요</b></div>
            <p className="st-hint" style={{ marginTop: '0.5rem' }}>말소리가 들어가고 있어요. 작아지거나 끊기면 여기에 크게 알립니다.</p>
          </div>
          <div>
            <p className="st-hint">방금 온 알림</p>
            <p className="st-big">후원 · 시청자4님 5,000원</p>
            <p>“오늘도 잘 봤어요!” · 화면 테두리도 한 번 깜빡입니다</p>
            <div className="st-row" style={{ marginTop: '0.75rem' }}>
              <button type="button" className="button primary" aria-keyshortcuts={shortcut('noticeOk')} onClick={checkNotice}>확인했어요<KeyHint k="noticeOk" /></button>
              <button type="button" className="button" aria-keyshortcuts={shortcut('noticePast')} onClick={pastNotices}>지난 알림 보기<KeyHint k="noticePast" /></button>
            </div>
          </div>
        </section>
      )}

      <div className="st-onair-grid">
        <div>
          <div className="st-screen">
            송출 중인 화면
            {help.hearing && <p className="st-screen-caption"><span>[나]</span>이제 배추에 양념을 바를게요<small>[효과음] 후원 알림음 · 자막은 약 3초 늦게 나옵니다</small></p>}
          </div>
          <dl className="st-status">
            <div><dt>연결 상태</dt><dd>좋음 · 끊김 없음</dd></div>
            <div><dt>마이크</dt><dd>켜짐 · 소리 들어감</dd></div>
            <div><dt>시청자</dt><dd>1,024명</dd></div>
            <div><dt>자막 지연</dt><dd>약 3초</dd></div>
            <div><dt>장면 해설</dt><dd>켜짐 · 최근 해설 12초 전</dd></div>
            <div><dt>후원</dt><dd>오늘 23건 · 128,000원</dd></div>
          </dl>
          <div className="st-said"><b>방금 나간 장면 해설</b>방송인이 배추에 양념을 바르고 있습니다.</div>
          <section className="st-box" aria-labelledby="news-title">
            <div className="st-box-head"><h2 id="news-title">소식</h2></div>
            <ul className="st-lines st-focus-list" role="list" tabIndex={0} aria-labelledby="news-title">
              {NEWS.map(([when, what]) => <li key={what} className="st-line"><span className="st-hint" style={{ width: '3rem' }}>{when}</span><span>{what}</span></li>)}
            </ul>
          </section>
        </div>

        <section className="st-box st-chat" aria-labelledby="chat-title">
          <div className="st-box-head">
            <h2 id="chat-title">채팅과 후원</h2>
            <button type="button" className="button st-outline" aria-pressed={paused} aria-keyshortcuts={shortcut('chatStop')} onClick={toggleChat}>{paused ? '채팅 다시 열기' : '채팅 멈춤'}<KeyHint k="chatStop" /></button>
          </div>
          <p className="st-hint" style={{ marginBottom: '0.75rem' }}>문제 있는 시청자는 바로 막을 수 있어요.</p>
          <ol className="st-chat-list" aria-label="채팅">
            {chats.map((chat, index) => (
              <li key={chat.id} className={[chat.gift && 'donated', help.visual && help.readChat && index === 0 && 'reading'].filter(Boolean).join(' ')}>
                <div><small className="st-hint">{chat.name}{help.visual && help.readChat && index === 0 && ' · 지금 읽는 중'}</small><p>{chat.text}</p></div>
                {chat.name !== '방송인' && (
                  <button type="button" className="button st-danger" aria-keyshortcuts={chat === top ? shortcut('restrict') : undefined} onClick={() => setDialog({ restrict: chat })}>
                    활동 제한<span className="sr-only">: {chat.name}</span>{chat === top && <KeyHint k="restrict" />}
                  </button>
                )}
              </li>
            ))}
          </ol>
          <div className="st-hidden">
            <div><b>가려진 채팅 1개</b><p className="st-hint">비하하는 말이라 가렸어요</p></div>
            <button type="button" className="button st-outline" onClick={() => announce('가려진 채팅: 비하하는 말이 들어 있어 가렸습니다.')}>가려진 채팅 보기</button>
          </div>
          <form className="st-chat-form" onSubmit={send}>
            <input className="st-input" aria-label="답변 쓰기" placeholder="답변 쓰기 — “방송인” 표시로 보여요" value={text} maxLength={200} onChange={(event) => setText(event.target.value)} />
            <button type="submit" className="button primary">보내기{help.keys && <kbd className="st-kbd" aria-hidden="true">Enter</kbd>}</button>
          </form>
        </section>
      </div>

      <section className="st-box st-focus st-questions">
        <div>
          <div className="st-box-head"><h2>답하지 못한 질문 {QUESTIONS.length}개</h2></div>
          <ul className="st-lines" role="list">
            {QUESTIONS.map((question, index) => (
              <li key={question.id} className="st-line">
                <div className="st-grow"><span className={later.includes(question.id) ? 'st-meta st-accent' : 'st-meta'}>{question.who}{later.includes(question.id) && ' · 시청자에게 “곧 답할게요” 표시 중'}</span>{question.text}</div>
                <button type="button" className="button" onClick={() => setText(`@${question.who.split(' ')[0]} `)}>답 쓰기</button>
                {later.includes(question.id)
                  ? <button type="button" className="button st-outline" onClick={() => setLater(later.filter((id) => id !== question.id))}>표시 지우기</button>
                  : <button type="button" className="button st-outline" aria-keyshortcuts={index === 0 ? shortcut('later') : undefined} onClick={() => showLater(question.id)}>곧 답할게요{index === 0 && <KeyHint k="later" />}</button>}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <div className="st-box-head">
            <h2>미리 써 둔 답 · 시청자1에게</h2>
            <button type="button" className="button st-outline" onClick={() => announce('새 답 만들기 창은 아직 준비 중입니다.')}>새 답 만들기</button>
          </div>
          <ul className="st-lines" role="list">
            {READY.map((answer) => (
              <li key={answer} className="st-line">
                <span className="st-grow">{answer}</span>
                <button type="button" className="button primary" onClick={() => { setChats((old) => [...old, { id: `me${old.length}`, name: '방송인', text: answer }]); announce('미리 써 둔 답을 보냈습니다.') }}>보내기<span className="sr-only">: {answer}</span></button>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {dialog === 'assist' && <AssistDialog onClose={() => setDialog(null)} />}
      {dialog === 'done' && <StreamDoneDialog done={{ liveId: 'sample', title: '함께 만드는 김장', seconds, peak: 1024, replay: true, picture: null }} onClose={() => setDialog(null)} />}
      {dialog === 'remote' && (
        <Modal title={`리모컨 ${help.visual ? '시각 지원 켬' : help.hearing ? '청각 지원 켬' : '기본'}`} onClose={() => setDialog(null)}>
          {(close) => (
            <div className="st-remote">
              <button type="button" className="button st-close" onClick={close}>닫기{(help.visual || help.hearing) && <kbd className="st-kbd" aria-hidden="true">Esc</kbd>}</button>
              <div className="st-callout">
                <p><b>{help.hearing ? '후원 · 시청자4님 5,000원' : '방송 중 · 연결 좋음'}</b></p>
                <p>{help.visual ? (help.readChat ? '지금 읽는 중: “양념 비율 알려 주세요”' : '채팅 듣기: 꺼짐') : help.hearing ? '방송 중 · 연결 좋음' : `시청자 1,024명 · ${clock(seconds)} 지남`}</p>
                <p className="st-hint">{help.visual ? '버튼을 누르면 결과를 소리로 알려 줍니다.' : help.hearing ? '마이크 소리: 알맞아요' : '마이크 켜짐 · 채팅 나오는 중'}</p>
              </div>
              <button type="button" className="st-big-button" aria-pressed={paused} onClick={toggleChat}>{paused ? '채팅 다시 열기' : '채팅 멈춤'}<KeyHint k="chatStop" /></button>
              <p className="st-hint">지금: {paused ? '멈춤' : '나오는 중'}</p>
              <button type="button" className="st-big-button" onClick={toggleRead}>채팅 듣기 {help.readChat ? '끄기' : '켜기'}<KeyHint k="readChat" /></button>
              <p className="st-hint">지금: {help.readChat ? '켜짐' : '꺼짐'}</p>
              <p className="st-hint">마이크와 방송 끝내기는 방송 프로그램(OBS)에서 합니다.</p>
            </div>
          )}
        </Modal>
      )}
      {dialog && typeof dialog === 'object' && 'restrict' in dialog && <RestrictDialog chat={dialog.restrict} onClose={() => setDialog(null)} onDone={(period) => {
        setChats((old) => old.filter((item) => item.id !== dialog.restrict.id))
        setDialog({ restricted: dialog.restrict, period, text: restrictedText(period) })
      }} />}
      {dialog && typeof dialog === 'object' && 'restricted' in dialog && (
        <Modal title={`${dialog.restricted.name}님을 제한했어요`} onClose={() => setDialog(null)}>
          {(close) => (
            <div className="st-dialog">
              <p>{dialog.text}</p>
              <p className="st-callout">소리: “{dialog.restricted.name}님을 {dialog.period}{dialog.period === '풀어 줄 때까지' ? '' : ' 동안'} 제한했어요”</p>
              <p className="st-callout">글: 같은 내용을 화면에 큰 글자로 표시</p>
              <p className="st-hint">잘못 막았다면 바로 되돌릴 수 있어요.</p>
              <div className="st-button-row">
                <button type="button" className="button st-blue-line" onClick={() => { setChats((old) => [...old, dialog.restricted]); announce(`${dialog.restricted.name}님의 제한을 풀었습니다.`); close() }}>되돌리기</button>
                <button type="button" className="button" autoFocus onClick={close}>닫기</button>
              </div>
            </div>
          )}
        </Modal>
      )}
    </div>
  )
}

// 활동 제한 확인 창(Figma S5-1). 잘못 누르는 일을 막으려고 창이 열리면 [취소]에 먼저 초점이 간다
function RestrictDialog({ chat, onClose, onDone }: { chat: Chat; onClose: () => void; onDone: (period: string) => void }) {
  const [period, setPeriod] = useState<string>(PERIODS[0][0])
  const cancelRef = useRef<HTMLButtonElement>(null)
  // showModal()은 첫 버튼(기간)에 초점을 두므로, Figma 부록대로 [취소]로 옮긴다
  useEffect(() => { const timer = setTimeout(() => cancelRef.current?.focus()); return () => clearTimeout(timer) }, [])
  return (
    <Modal title={`${chat.name}님의 활동을 제한할까요?`} onClose={onClose}>
      {(close) => (
        <div className="st-dialog">
          <div><p className="st-hint">막을 사람</p><p><b>{chat.name}</b></p></div>
          <div><p className="st-hint">문제가 된 채팅</p><p>{chat.text}</p></div>
          <div>
            <p className="st-hint" id="period-label">기간</p>
            <div className="st-chips" role="group" aria-labelledby="period-label">
              {PERIODS.map(([name]) => <button key={name} type="button" className="st-chip" aria-pressed={period === name} onClick={() => setPeriod(name)}>{name}</button>)}
            </div>
          </div>
          <p className="st-callout">제한하면 이 시청자는 채팅을 쓸 수 없어요.<br />잘못 눌러도 [되돌리기]로 풀 수 있어요.</p>
          <p className="st-hint">창이 열리면 [취소]가 먼저 선택되어 있어요.</p>
          <div className="st-button-row">
            <button ref={cancelRef} type="button" className="button" onClick={close}>취소</button>
            <button type="button" className="button st-danger-fill" onClick={() => onDone(period)}>제한하기</button>
          </div>
        </div>
      )}
    </Modal>
  )
}
