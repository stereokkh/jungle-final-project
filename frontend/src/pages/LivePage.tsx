import { useEffect, useRef, useState, type CSSProperties, type FormEvent, type ReactNode, type RefObject } from 'react'
import { Link, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { speak, stopSpeaking } from '../a11y/speech'
import { showsSounds, showsSpeech, useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import HeldNotices from '../app/HeldNotices'
import { useMember } from '../app/useMember'
import { USE_SAMPLE } from '../data/api'
import { tierOf, won } from '../data/donation'
import { headingOf } from '../data/format'
import { CHATS, findVideo, LIVES, LIVE_LINES, LIVE_QUESTION, LIVE_SCENE, type Chat } from '../data/sample'
import { channelPath, hasCaptions, hasDescription, pathOf, type Video } from '../data/types'
import { useViewer } from '../data/ViewerProvider'
import DonateDialog, { VisualDonateDialog } from '../features/live/DonateDialog'
import EmojiPicker from '../features/live/EmojiPicker'
import Reactions from '../features/live/Reactions'
import { nowPlaying } from '../features/player/mini'
import PlayerFrame, { PlayerButton } from '../features/player/PlayerFrame'
import { useCaptionKind } from '../features/player/captionKind'
import { usePlayer } from '../features/player/usePlayer'
import { usePlayerState } from '../features/player/usePlayerState'
import { useTheater } from '../features/player/theater'
import Actions from '../features/videos/Actions'
import { CompactCard, NumberedList, Picture } from '../features/videos/cards'
import Description from '../features/videos/Description'
import SubscribeButton from '../features/videos/SubscribeButton'
import ListenButton from '../features/voice/ListenButton'
import Avatar from '../shared/Avatar'
import Icon from '../shared/Icon'
import NotFoundPage from './NotFoundPage'

export default function LivePage() {
  const video = findVideo(useParams().liveId)
  if (!video?.live) return <NotFoundPage title="라이브를 찾을 수 없습니다" text="방송이 끝났거나 주소가 바뀌었습니다." />
  return <Live key={video.video_id} video={video} />
}

function Live({ video }: { video: Video }) {
  const titleRef = usePage(video.title)
  const { support } = useSupport()
  const { dialog, toast, soon } = useApp()
  const { signedIn, watch } = useViewer()
  const member = useMember()
  const [autoplay] = useState(() => navigator.userActivation?.hasBeenActive ?? false)
  const { player: remote } = usePlayer(video, autoplay, false)
  const playing = !usePlayerState(remote, (state) => state.paused)
  const [lineIndex, setLineIndex] = useState(3) // 예시 자막의 지금 줄
  const [pastOpen, setPastOpen] = useState(false)
  const [chatOpen, setChatOpen] = useState(true)
  const [theater, toggleTheater] = useTheater()
  const [donating, setDonating] = useState(false)
  const [chats, setChats] = useState(CHATS)
  const [blocked, setBlocked] = useState<string[]>([]) // 차단한 사람의 채팅은 나에게만 보이지 않는다
  const [chatMenu, setChatMenu] = useState<{ name: string; anchor: HTMLElement } | null>(null)
  const showChatRef = useRef<HTMLButtonElement>(null)
  const chatRef = useRef<HTMLInputElement>(null)
  const [emojiOpen, setEmojiOpen] = useState(false)
  const [reactionsOn, setReactionsOn] = useState(true)
  const [optionsFrom, setOptionsFrom] = useState<HTMLElement | null>(null) // 채팅의 옵션 메뉴를 연 버튼

  // 라이브 자막은 웹소켓으로 받을 예정이다. 지금은 예시 줄을 4초마다 넘긴다.
  const running = playing && dialog === null
  useEffect(() => {
    if (playing) watch(video)
  }, [playing, video, watch])
  useEffect(() => {
    nowPlaying.set(playing)
    return () => nowPlaying.set(false)
  }, [playing])
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setLineIndex((index) => (index + 1) % LIVE_LINES.length), 4000)
    return () => clearInterval(timer)
  }, [running])

  // CC와 해설은 이 방송을 보는 동안만 바꾼다. 처음 값은 저장된 설정이고, 바꿔도 설정을 덮어쓰지 않는다(#153 완료 기준 2).
  useEffect(() => remote.setCaptions(support.captions), [remote, support.captions])
  useEffect(() => remote.setDescription(support.description), [remote, support.description])
  const captionsOn = hasCaptions(video) && usePlayerState(remote, (state) => state.captionsOn)
  const kind = useCaptionKind(remote)
  const withSounds = showsSounds(kind)
  const descriptionOn = hasDescription(video) && usePlayerState(remote, (state) => state.descriptionOn)
  const line = LIVE_LINES[lineIndex]

  function toggleCaptions() {
    remote.setCaptions(!captionsOn)
    announce(captionsOn ? '자막을 껐습니다.' : '자막을 켰습니다.')
  }
  function toggleDescription() {
    remote.setDescription(!descriptionOn)
    if (descriptionOn) stopSpeaking()
    announce(descriptionOn ? '장면 해설을 껐습니다.' : '장면 해설을 켰습니다.')
  }
  // 채팅은 저절로 읽지 않는다. 누르면 가장 최근 다섯 개와 후원을 쓴 그대로 읽는다.
  const seen = chats.filter((chat) => !blocked.includes(chat.name))
  function chatsText() {
    const recent = seen.filter((chat) => !chat.amount).slice(-5)
    const gifts = seen.filter((chat) => chat.amount).slice(-5)
    return `최근 채팅 ${recent.length}개입니다. ${recent.map(({ name, text }) => `${name}님, ${text}`).join('. ')}. `
      + (gifts.length > 0 ? `후원 ${gifts.length}개입니다. ${gifts.map(({ name, text, amount }) => `${name}님, ${won(amount!)}${text && `, ${text}`}`).join('. ')}.` : '후원은 없습니다.')
  }
  const replay = () => speak(LIVE_SCENE)
  useVoiceCommands(support.visual ? [
    { phrase: '새 채팅 듣기', run: () => speak(chatsText()) },
    ...(hasDescription(video) ? [{ phrase: '해설 다시 듣기', run: replay }] : []),
    { phrase: playing ? '멈춰 줘' : '재생해 줘', run: remote.toggle },
  ] : [])

  const player = (
    <PlayerFrame
      label="라이브 플레이어"
      player={remote}
      live
      screen={<div className="video-screen sample-screen"><Picture video={video} /></div>}
      status={null}
      overlay={descriptionOn && playing && <div className="player-cards"><div className="player-card"><b>장면 해설</b>{LIVE_SCENE}</div></div>}
      captions={captionsOn && (
        <>
          {line.answer && <span className="question"><b>답하는 질문</b> {LIVE_QUESTION}</span>}
          {line.sound && withSounds && <span className="sound">[{line.text}]</span>}
          {!line.sound && showsSpeech(kind) && <span className="speech">{withSounds && <b>진행자: </b>}{line.text}</span>}
        </>
      )}
      time={<><span className="live-dot" aria-hidden="true" />라이브</>}
      options={
        <>
          <PlayerButton text="CC" label="실시간 자막 CC" pressed={captionsOn} disabled={!hasCaptions(video)} onClick={toggleCaptions} />
          <PlayerButton text="AD" label="장면 해설 AD, 장면을 말로 설명" pressed={descriptionOn} disabled={!hasDescription(video)} onClick={toggleDescription} />
        </>
      }
      captionsOn={captionsOn}
      onToggleCaptions={toggleCaptions}
      descriptionOn={descriptionOn}
      onToggleDescription={toggleDescription}
      hasCaptions={hasCaptions(video)}
      hasDescription={hasDescription(video)}
      theater={theater}
      onToggleTheater={toggleTheater}
      path={pathOf(video)}
    />
  )
  const title = <h1 ref={titleRef} tabIndex={-1} className="video-title">{video.title}</h1>
  const send = (chat: Chat) => setChats([...chats, chat])
  const write = signedIn ? (
    <ChatForm inputRef={chatRef} emojiOpen={emojiOpen} onEmoji={() => setEmojiOpen(!emojiOpen)} onSend={(text) => { send({ name: '나', text }); announce('채팅을 보냈습니다.') }} />
  ) : (
    <button type="button" className="button" onClick={() => member('채팅을 쓰려면', () => {})}>로그인하고 채팅 쓰기</button>
  )
  // 커서가 있던 자리에 넣고 창은 열어 둔다. 이어서 여러 개를 넣을 수 있다.
  function addEmoji(icon: string, name: string) {
    const input = chatRef.current!
    input.setRangeText(icon, input.selectionStart ?? input.value.length, input.selectionEnd ?? input.value.length, 'end')
    announce(`${name}, 채팅에 넣었습니다.`)
  }
  function closeEmoji() {
    setEmojiOpen(false)
    chatRef.current?.form?.querySelector<HTMLButtonElement>('.emoji-open')?.focus()
  }
  const emojiPicker = emojiOpen && signedIn && <EmojiPicker onPick={addEmoji} onClose={closeEmoji} />
  const donate = () => member('후원하려면', () => setDonating(true))
  const Donate = support.visual ? VisualDonateDialog : DonateDialog
  const donateDialog = donating && (
    <Donate
      channel={video.channel.name}
      onClose={() => setDonating(false)}
      onDonate={(amount, text) => {
        send({ name: '나', text, amount, at: Date.now() })
        toast(`${won(amount)}을 후원했습니다. 시연이라 실제로 결제되지 않았습니다.`)
      }}
    />
  )

  const owner = (
    <div className="owner">
      <Link to={channelPath(video.channel.name)}><Avatar name={video.channel.name} /><span><b>{video.channel.name}</b><small>구독자 2.43만명</small></span></Link>
      <SubscribeButton channel={video.channel.name} />
      <div className="actions"><Actions video={video} /></div>
    </div>
  )
  const description = <Description video={video} foldable heading={headingOf(video)} />
  const others = LIVES.filter((live) => live.video_id !== video.video_id)
  if (support.visual) {
    // 시청 화면과 같은 차례: 제목, 플레이어, 듣기 버튼, 채팅과 후원, 채널과 설명, 다른 라이브
    return (
      <div className={`page visual-watch${theater ? ' theater' : ''}`}>
        {title}
        {player}
        <HeldNotices />
        <div className="big-buttons two">
          {/* 라이브의 해설을 다시 들을 수 있는지는 해설을 보내는 방식에 달려 있다(#93에서 확인 중) */}
          <button type="button" className="big" disabled={!hasDescription(video)} onClick={replay}><Icon name="back" />해설 다시 듣기</button>
          <ListenButton label="새 채팅 듣기" text={chatsText} />
        </div>
        <section className="chat" aria-label="실시간 채팅">
          <h2>실시간 채팅</h2>
          <div className="chat-write">
            {write}
            <Reactions flowing={false} />
            <button type="button" className="button" onClick={donate}><Icon name="money" />후원하기</button>
          </div>
          {emojiPicker}
          <ChatList chats={seen} />
        </section>
        {owner}
        {description}
        {others.length > 0 && <section className="visual-next" aria-label="다른 라이브"><h2>다른 라이브</h2><NumberedList videos={others} /></section>}
        {donateDialog}
      </div>
    )
  }

  return (
    <div className={`watch live${theater ? ' theater' : ''}${chatOpen ? '' : ' no-chat'}`}>
      <div className="watch-player">{player}</div>
      {chatOpen ? (
        <section className="chat" aria-label="실시간 채팅">
          <h2><span>실시간 채팅</span>
            <button type="button" className="icon-button" aria-label="채팅 옵션" aria-haspopup="dialog" data-tip="옵션 더보기" onClick={(event) => setOptionsFrom(event.currentTarget)}><Icon name="more" /></button>
            <button
              type="button"
              className="icon-button"
              aria-label="채팅 숨기기"
              onClick={() => { setChatOpen(false); requestAnimationFrame(() => showChatRef.current?.focus()) }}
            >
              <Icon name="close" />
            </button>
          </h2>
          <Pinned chats={seen} />
          <ChatList chats={seen} onMenu={(name, anchor) => setChatMenu({ name, anchor })} />
          <div className="chat-write">
            {write}
            <button type="button" className="icon-button filled" aria-label="후원하기" data-tip="후원하기" onClick={donate}><Icon name="money" /></button>
            <Reactions flowing={USE_SAMPLE && playing && reactionsOn} />
          </div>
          {emojiPicker}
        </section>
      ) : (
        <div className="chat-closed"><button ref={showChatRef} type="button" className="button outline" onClick={() => setChatOpen(true)}>채팅 보기</button></div>
      )}
      <div className="watch-info">
        {title}
        {owner}
        {description}
        <section className="past-captions" aria-label="지난 자막">
          <button type="button" className="button" aria-expanded={pastOpen} onClick={() => setPastOpen(!pastOpen)}>
            <Icon name="text" />{pastOpen ? '지난 자막 닫기' : '지난 자막 보기'}
          </button>
          {pastOpen && (
            <div className="past" tabIndex={0} role="region" aria-label="지난 자막 목록">
              {LIVE_LINES.slice(0, lineIndex + 1).map((past, index) => <p key={index}>{past.sound ? `[${past.text}]` : past.text}</p>)}
            </div>
          )}
        </section>
      </div>
      <div className="watch-next">
        {others.length > 0 && (
          <section aria-label="다른 라이브">
            <h2>다른 라이브</h2>
            <ul role="list" className="next-list">{others.map((live) => <li key={live.video_id}><CompactCard video={live} /></li>)}</ul>
          </section>
        )}
      </div>
      {donateDialog}
      {optionsFrom && (
        <Modal title="채팅 옵션" anchor={optionsFrom} onClose={() => setOptionsFrom(null)}>
          {(close) => (
            <>
              <div className="menu">
                <button type="button" onClick={() => { close(); setReactionsOn(!reactionsOn); toast(reactionsOn ? '다른 시청자의 리액션을 숨겼습니다.' : '다른 시청자의 리액션을 다시 보여 줍니다.') }}><Icon name={reactionsOn ? 'hide' : 'heart'} />{reactionsOn ? '떠오르는 리액션 숨기기' : '떠오르는 리액션 보기'}</button>
                <button type="button" onClick={() => { close(); soon('의견 보내기') }}><Icon name="flag" />의견 보내기</button>
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
      {chatMenu && (
        <Modal title={`${chatMenu.name} 채팅`} anchor={chatMenu.anchor} onClose={() => setChatMenu(null)}>
          {(close) => (
            <>
              <div className="menu">
                <button type="button" onClick={() => { close(); member('신고하려면', () => soon('신고')) }}><Icon name="flag" />신고</button>
                <button type="button" onClick={() => { close(); setBlocked([...blocked, chatMenu.name]); toast(`${chatMenu.name}님의 채팅을 숨겼습니다.`) }}><Icon name="hide" />차단</button>
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
    </div>
  )
}

// 큰 후원은 금액에 따라 정해진 시간 동안 채팅 맨 위에 고정된다
function Pinned({ chats }: { chats: Chat[] }) {
  const [now, setNow] = useState(Date.now)
  const [opened] = useState(Date.now)
  const endOf = ({ amount, at }: Chat) => (at ?? opened) + tierOf(amount!).minutes * 60_000
  const pinned = chats.filter((chat) => chat.amount && endOf(chat) > now)
  useEffect(() => {
    if (pinned.length === 0) return
    const timer = setInterval(() => setNow(Date.now()), 5000)
    return () => clearInterval(timer)
  }, [pinned.length])
  if (pinned.length === 0) return null
  return (
    <ul role="list" className="pinned" aria-label="고정된 후원">
      {pinned.toReversed().map((chat, index) => (
        <li key={index} style={{ '--tier': tierOf(chat.amount!).back, '--on-tier': tierOf(chat.amount!).text } as CSSProperties}><Avatar name={chat.name} /><span className="sr-only">{chat.name}님, </span>{won(chat.amount!)}</li>
      ))}
    </ul>
  )
}

// onMenu를 주면 아이콘이나 이름을 눌렀을 때 신고·차단 메뉴를 연다(유튜브 라이브 채팅과 같다).
// 채팅마다 Tab이 멈추지 않도록 마지막 채팅에만 멈추고, 위아래 화살표로 다른 채팅으로 옮긴다.
function ChatList({ chats, onMenu }: { chats: Chat[]; onMenu?: (name: string, anchor: HTMLElement) => void }) {
  const last = chats.findLastIndex((chat) => chat.name !== '나')
  const who = (chat: Chat, index: number, content: ReactNode) => (onMenu && chat.name !== '나' ? (
    <button
      type="button"
      className="chat-name"
      aria-haspopup="dialog"
      tabIndex={index === last ? 0 : -1}
      onClick={(event) => onMenu(chat.name, event.currentTarget)}
      onKeyDown={(event) => {
        if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
        event.preventDefault()
        const names = [...ref.current!.querySelectorAll<HTMLButtonElement>('.chat-name')]
        names[names.indexOf(event.currentTarget) + (event.key === 'ArrowUp' ? -1 : 1)]?.focus()
      }}
    >
      {content}<span className="sr-only">, 신고·차단 메뉴</span>
    </button>
  ) : content)
  const ref = useRef<HTMLDivElement>(null)
  const atEnd = useRef(true) // 위로 올려 지난 채팅을 읽는 동안에는 새 채팅이 와도 옮기지 않는다
  useEffect(() => {
    if (atEnd.current || chats.at(-1)?.name === '나') ref.current!.scrollTop = ref.current!.scrollHeight
  }, [chats])
  return (
    <div
      ref={ref}
      className="chat-list"
      tabIndex={0}
      role="region"
      aria-label="채팅 목록"
      onScroll={(event) => {
        const { scrollTop, scrollHeight, clientHeight } = event.currentTarget
        atEnd.current = scrollHeight - scrollTop - clientHeight < 24
      }}
    >
      {chats.map((chat, index) => (chat.amount ? (
        <div key={index} className="donation" style={{ '--tier': tierOf(chat.amount).back, '--on-tier': tierOf(chat.amount).text } as CSSProperties}>
          <p>{who(chat, index, <><Avatar name={chat.name} /><span><b>{chat.name}</b><strong>{won(chat.amount)} 후원</strong></span></>)}</p>
          {chat.text && <p>{chat.text}</p>}
        </div>
      ) : (
        <p key={index} className="chat-line">{who(chat, index, <><Avatar name={chat.name} /><b>{chat.name}</b></>)} <span>{chat.text}</span></p>
      )))}
    </div>
  )
}

// 이모티콘 버튼은 유튜브처럼 입력칸 안 오른쪽 끝에 둔다
function ChatForm({ inputRef, emojiOpen, onEmoji, onSend }: { inputRef: RefObject<HTMLInputElement | null>; emojiOpen: boolean; onEmoji: () => void; onSend: (text: string) => void }) {
  const { support } = useSupport()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = String(new FormData(event.currentTarget).get('chat')).trim()
    if (!text) return
    event.currentTarget.reset()
    onSend(text)
  }
  return (
    <form className="write" onSubmit={submit}>
      <input ref={inputRef} name="chat" aria-label="채팅 쓰기" placeholder="채팅…" autoComplete="off" />
      {support.visual
        ? <><button type="submit" className="button primary">보내기</button><button type="button" className="button emoji-open" aria-expanded={emojiOpen} onClick={onEmoji}><Icon name="smile" />이모티콘</button></>
        : (
          <>
            <button type="button" className="emoji-open" aria-label="이모티콘 추가" aria-expanded={emojiOpen} data-tip="이모티콘" onClick={onEmoji}><Icon name="smile" /></button>
            <button type="submit" className="icon-button chat-send" aria-label="보내기" data-tip="보내기"><Icon name="send" /></button>
          </>
        )}
    </form>
  )
}
