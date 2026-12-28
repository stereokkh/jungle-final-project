import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { speak, stopSpeaking } from '../a11y/speech'
import { showsCaption, useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import PageBottom from '../app/PageBottom'
import { useIsMobile } from '../app/useIsMobile'
import { useMember } from '../app/useMember'
import { viewsOf } from '../data/format'
import { CHATS, findVideo, LIVE_LINES, LIVE_QUESTION, LIVE_SCENE, type Chat } from '../data/sample'
import { channelPath, hasCaptions, hasDescription, type Video } from '../data/types'
import { useViewer } from '../data/ViewerProvider'
import DonateDialog from '../features/live/DonateDialog'
import PlayerFrame, { CaptionToggles, PlayerButton } from '../features/player/PlayerFrame'
import { useCaptionsOn } from '../features/player/useCaptionsOn'
import SubscribeButton from '../features/videos/SubscribeButton'
import Avatar from '../shared/Avatar'
import Icon from '../shared/Icon'
import NotFoundPage from './NotFoundPage'

export default function LivePage() {
  const video = findVideo(useParams().liveId)
  if (!video?.live) return <NotFoundPage title="라이브를 찾을 수 없습니다" text="방송이 끝났거나 주소가 바뀌었습니다." />
  return <Live key={video.video_id} video={video} />
}

const won = (amount: number) => `${amount.toLocaleString('ko-KR')}원`

function Live({ video }: { video: Video }) {
  const titleRef = usePage(video.title)
  const mobile = useIsMobile()
  const { support, toggleVisualOption } = useSupport()
  const { dialog, toast } = useApp()
  const { signedIn, watch } = useViewer()
  const member = useMember()
  const [playing, setPlaying] = useState(() => navigator.userActivation?.hasBeenActive ?? false)
  const [muted, setMuted] = useState(false)
  const [captionsOn, setCaptions] = useCaptionsOn(hasCaptions(video))
  const [localDescription, setLocalDescription] = useState(false)
  const [lineIndex, setLineIndex] = useState(3) // 예시 자막의 지금 줄
  const [pastOpen, setPastOpen] = useState(false)
  const [allChats, setAllChats] = useState(false)
  const [donating, setDonating] = useState(false)
  const [chats, setChats] = useState(CHATS)

  // 라이브 자막은 웹소켓으로 받을 예정이다. 지금은 예시 줄을 4초마다 넘긴다.
  const running = playing && dialog === null
  useEffect(() => {
    if (playing) watch(video)
  }, [playing, video, watch])
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setLineIndex((index) => (index + 1) % LIVE_LINES.length), 4000)
    return () => clearInterval(timer)
  }, [running])

  const descriptionOn = hasDescription(video) && (support.visual ? support.description : localDescription)
  const line = LIVE_LINES[lineIndex]
  const donations = chats.filter((chat) => chat.amount)

  function toggleDescription() {
    if (support.visual) toggleVisualOption('description', true)
    else setLocalDescription(!localDescription)
    if (descriptionOn) stopSpeaking()
    announce(descriptionOn ? '장면 해설을 껐습니다.' : '장면 해설을 켰습니다.')
  }
  function readChats() {
    speak(
      `방송인이 답하는 질문. ${LIVE_QUESTION}. 비슷한 질문 3개. 인사와 응원 18개. ` +
        `후원 ${donations.length}건, ${donations.map((chat) => `${chat.name}님 ${won(chat.amount!)}`).join(', ')}.`,
    )
  }

  const player = (
    <PlayerFrame
      label="라이브 플레이어"
      status={playing ? '라이브 화면' : <><Icon name="pause" /> 멈춤</>}
      overlay={
        <>
          <div className="live-status"><span className="live-mark">LIVE</span><span>{viewsOf(video)}</span></div>
          {descriptionOn && playing && <div className="player-cards"><div className="player-card"><b>장면 해설</b>{LIVE_SCENE}</div></div>}
        </>
      }
      captions={captionsOn && (
        <>
          {line.answer && <span className="question"><b>답하는 질문</b> {LIVE_QUESTION}</span>}
          {line.sound && showsCaption(support, 'soundCaptions') && <span className="sound">[{line.text}]</span>}
          {!line.sound && showsCaption(support, 'speechCaptions') && <span className="speech"><b>[진행자]</b> {line.text}</span>}
        </>
      )}
      controls={
        <>
          <PlayerButton icon={playing ? 'pause' : 'play'} label={playing ? '일시정지' : '재생'} onClick={() => setPlaying(!playing)} />
          <PlayerButton icon={muted ? 'muted' : 'sound'} label="음소거" pressed={muted} onClick={() => setMuted(!muted)} />
          <span className="player-time">● 실시간</span>
        </>
      }
      options={
        <>
          {support.hearing && captionsOn && !mobile && <CaptionToggles className="player-toggle" />}
          <PlayerButton text="CC" label="실시간 자막 CC" pressed={captionsOn} disabled={!hasCaptions(video)} onClick={() => setCaptions(!captionsOn)} />
          <PlayerButton text="AD" label="장면 해설 AD" pressed={descriptionOn} disabled={!hasDescription(video)} onClick={toggleDescription} />
        </>
      }
    />
  )
  const head = (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="video-title">{video.title}</h1>
      <div className="owner">
        <Avatar name={video.channel.name} />
        <Link to={channelPath(video.channel.name)}><b>{video.channel.name}</b><small>{viewsOf(video)}</small></Link>
        <SubscribeButton channel={video.channel.name} />
      </div>
      {support.hearing && (
        <>
          {mobile && captionsOn && <div className="row caption-toggles"><CaptionToggles className="toggle" /></div>}
          <button type="button" className="button primary" aria-expanded={pastOpen} onClick={() => setPastOpen(!pastOpen)}>
            <Icon name="text" />지난 자막
          </button>
          {pastOpen && (
            <div className="past" tabIndex={0} role="region" aria-label="지난 자막 목록">
              {LIVE_LINES.slice(0, lineIndex + 1).map((past, index) => <p key={index}>{past.sound ? `[${past.text}]` : past.text}</p>)}
            </div>
          )}
        </>
      )}
    </>
  )
  const send = (chat: Chat) => setChats([...chats, chat])
  const write = signedIn ? (
    <ChatForm onSend={(text) => { send({ name: '나', text }); announce('채팅을 보냈습니다.') }} />
  ) : (
    <button type="button" className="button" onClick={() => member('채팅을 쓰려면', () => {})}>로그인하고 채팅 쓰기</button>
  )

  const side = support.visual ? (
    // 채팅을 하나씩 읽지 않고 묶어서 읽는다. 묶는 기능은 아직 없어서 개수는 예시다.
    <section className="panel">
      <h2>채팅 묶음</h2>
      <p className="box"><b>답하는 질문</b> {LIVE_QUESTION}</p>
      <p>비슷한 질문 3개</p>
      <p>인사와 응원 18개</p>
      <p>후원 {donations.length}건: {donations.map((chat) => `${chat.name}님 ${won(chat.amount!)}`).join(', ')}</p>
      <button type="button" className="wide-button" onClick={readChats}><Icon name="sound" />채팅 묶음 듣기</button>
      <button type="button" className="button" aria-expanded={allChats} onClick={() => setAllChats(!allChats)}>전체 채팅</button>
      {allChats && <ChatList chats={chats} />}
      {write}
    </section>
  ) : (
    <section className="panel chat">
      <h2>채팅</h2>
      <ChatList chats={chats} />
      {write}
      <button type="button" className="button donate" onClick={() => member('후원하려면', () => setDonating(true))}><Icon name="gift" />후원하기</button>
    </section>
  )

  return (
    <div className="page">
      <div className="columns">
        <div>
          {player}
          {head}
          {support.visual && (
            <div className="big-buttons three">
              <button type="button" className="big primary" onClick={() => setPlaying(!playing)}><Icon name={playing ? 'pause' : 'play'} />{playing ? '멈춤' : '재생'}</button>
              <button type="button" className="big" disabled={!hasDescription(video)} onClick={toggleDescription}><Icon name="sound" />{descriptionOn ? '해설 켜짐' : '해설 꺼짐'}</button>
              <button type="button" className="big" onClick={() => speak(LIVE_SCENE)}><Icon name="back" />해설 다시 듣기</button>
            </div>
          )}
        </div>
        {side}
      </div>

      {support.visual && (
        <PageBottom>
          <button type="button" className="donate-bar" onClick={() => member('후원하려면', () => setDonating(true))}><Icon name="gift" />후원</button>
        </PageBottom>
      )}
      {donating && (
        <DonateDialog
          channel={video.channel.name}
          onClose={() => setDonating(false)}
          onDonate={(amount, text) => {
            send({ name: '나', text, amount })
            toast(`${won(amount)} 후원을 채팅에 보였습니다. 실제 결제는 되지 않았습니다.`)
          }}
        />
      )}
    </div>
  )
}

function ChatList({ chats }: { chats: Chat[] }) {
  const { support } = useSupport()
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    ref.current!.scrollTop = ref.current!.scrollHeight
  }, [chats])
  return (
    <div ref={ref} className="chat-list" tabIndex={0} role="region" aria-label="채팅 목록">
      {chats.map((chat, index) => (
        // 청각 지원에서는 후원 소식을 상자로 크게 보여 준다
        <p key={index} className={chat.amount && support.hearing ? 'donation' : undefined}>
          <b>{chat.name}{chat.amount && ` ${won(chat.amount)} 후원`}</b> {chat.amount ? `“${chat.text}”` : chat.text}
        </p>
      ))}
    </div>
  )
}

function ChatForm({ onSend }: { onSend: (text: string) => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = String(new FormData(event.currentTarget).get('chat')).trim()
    if (!text) return
    event.currentTarget.reset()
    onSend(text)
  }
  return (
    <form className="write" onSubmit={submit}>
      <input name="chat" aria-label="채팅 쓰기" placeholder="채팅 쓰기" autoComplete="off" />
      <button type="submit" className="button primary">보내기</button>
    </form>
  )
}
