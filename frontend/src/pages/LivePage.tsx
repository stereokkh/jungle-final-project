import { useEffect, useRef, useState, type CSSProperties, type FormEvent, type ReactNode, type RefObject } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import { AFTER_FOCUS, announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import Retry, { playerOf } from '../a11y/Retry'
import { tipOf } from '../a11y/shortcuts'
import { speak, stopSpeaking } from '../a11y/speech'
import { showsSounds, showsSpeech, useSupport } from '../a11y/support'
import Switch from '../a11y/Switch'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import HeldNotices from '../app/HeldNotices'
import { useMember } from '../app/useMember'
import { ApiError, USE_SAMPLE } from '../data/api'
import { tierOf, won } from '../data/donation'
import { headingOf } from '../data/format'
import { useLive, useLives } from '../data/lives'
import { LIVE_LINES, LIVE_QUESTION, LIVE_SCENE, type Chat } from '../data/sample'
import { channelPath, hasCaptions, hasDescription, pathOf, type Video } from '../data/types'
import { session } from '../data/session'
import { onFailure, useViewer } from '../data/ViewerProvider'
import { useReactions, useSubscriberText } from '../data/community'
import DonateDialog, { VisualDonateDialog } from '../features/live/DonateDialog'
import EmojiPicker from '../features/live/EmojiPicker'
import Reactions from '../features/live/Reactions'
import { reasonOf, unsent, useChat } from '../features/live/useChat'
import { nowPlaying } from '../features/player/mini'
import PlayerFrame, { PlayerButton } from '../features/player/PlayerFrame'
import { useDescribed, useDescribedSource } from '../features/player/useLiveDescription'
import { useCaptionKind } from '../features/player/captionKind'
import { usePlayer } from '../features/player/usePlayer'
import { usePlayerState } from '../features/player/usePlayerState'
import { useCues } from '../features/player/useCues'
import { useTheater } from '../features/player/theater'
import VideoScreen from '../features/player/VideoScreen'
import CaptionBox, { ResetSpot, type Spot } from '../features/sound/CaptionBox'
import CaptionLine from '../features/sound/CaptionLine'
import FlyingWord from '../features/sound/FlyingWord'
import MusicBars, { inBars } from '../features/sound/MusicBars'
import { isSound } from '../features/sound/types'
import { useLiveCaptions } from '../features/sound/useLiveCaptions'
import { useShownCues } from '../features/sound/useShownCues'
import Actions from '../features/videos/Actions'
import { CompactCard, NumberedList, Picture } from '../features/videos/cards'
import Description from '../features/videos/Description'
import SubscribeButton from '../features/videos/SubscribeButton'
import ListenButton from '../features/voice/ListenButton'
import ChannelAvatar from '../features/videos/ChannelAvatar'
import Avatar from '../shared/Avatar'
import Icon from '../shared/Icon'
import NotFoundPage from './NotFoundPage'
import { Loading, Message } from './WatchPage'

export default function LivePage() {
  const { liveId = '' } = useParams()
  return <FindLive key={liveId} id={liveId} />
}

function FindLive({ id }: { id: string }) {
  const { data: video, status, problem, retry } = useLive(id)
  const { support } = useSupport()
  const { state } = useLocation()
  // 진짜 방송은 소리가 나므로 시청 화면과 같은 규칙으로 저절로 재생한다(WatchPage의 FindVideo)
  const [autoplay] = useState(() => (navigator.userActivation?.hasBeenActive ?? false) && (support.visual ? USE_SAMPLE || state?.play === true : !state?.wait))
  if (status === 'loading') return <Loading title="라이브를 불러오고 있습니다" />
  if (status === 'failed') return <Message title="라이브를 불러오지 못했습니다" text={problem} onRetry={retry} />
  if (!video?.live) return <NotFoundPage title="라이브를 찾을 수 없습니다" text="방송이 끝났거나 주소가 바뀌었습니다." />
  return <Live video={video} autoplay={autoplay} />
}

function Live({ video, autoplay }: { video: Video; autoplay: boolean }) {
  const titleRef = usePage(video.title)
  const { support, toggle } = useSupport()
  const { dialog, toast, soon } = useApp()
  const { signedIn, watch } = useViewer()
  const member = useMember()
  const described = useDescribed(video)
  // 해설을 켜 두고 쓰는 사람은 해설이 있는지 안 다음에 시작한다. 바로 시작하면 틀자마자 방송이 한 번 끊긴다.
  const [waitsFirst] = useState(support.description)
  const { player: remote, element } = usePlayer(video, autoplay && !(waitsFirst && described === 'checking'), false)
  const playing = !usePlayerState(remote, (state) => state.paused)
  const failed = usePlayerState(remote, (state) => state.failed)
  const waiting = usePlayerState(remote, (state) => state.waiting)
  const [lineIndex, setLineIndex] = useState(3) // 예시 자막의 지금 줄
  const [pastOpen, setPastOpen] = useState(false)
  const [chatOpen, setChatOpen] = useState(true)
  const [theater, toggleTheater] = useTheater()
  const [donating, setDonating] = useState(false)
  const [gifts, setGifts] = useState<Chat[]>([]) // 화면에 띄울 후원. 앞에서부터 하나씩 보인다
  const gift = gifts.at(0)
  const { chats, link, add, send, donate: sendGift } = useChat(video.video_id, (chat) => {
    if (blocked.includes(chat.name)) return
    setGifts((old) => [...old, chat].slice(-5))
    // 함께 보낸 말은 채팅이라 저절로 읽지 않는다. 내가 보낸 것은 토스트가 알린다.
    if (support.giftAloud && chat.name !== '나') announce(`${chat.name}님이 ${won(chat.amount!)}을 후원했습니다.`)
  })
  const [giving, setGiving] = useState(false) // 후원을 보내고 답을 기다리는 중
  const [problem, setProblem] = useState('') // 보내지 못한 까닭
  const [blocked, setBlocked] = useState<string[]>([]) // 차단한 사람의 채팅은 나에게만 보이지 않는다
  const [chatMenu, setChatMenu] = useState<{ name: string; anchor: HTMLElement } | null>(null)
  const showChatRef = useRef<HTMLButtonElement>(null)
  const chatRef = useRef<HTMLInputElement>(null)
  const [emojiOpen, setEmojiOpen] = useState(false)
  const [reactionsOn, setReactionsOn] = useState(true)
  const [optionsFrom, setOptionsFrom] = useState<HTMLElement | null>(null) // 채팅의 옵션 메뉴를 연 버튼

  // 예시 방송에서는 예시 줄을 4초마다 넘긴다. 진짜 방송은 아래의 useLiveCaptions가 받는다.
  const running = hasCaptions(video) && playing && dialog === null
  useEffect(() => {
    if (playing) watch(video)
  }, [playing, video, watch])
  useEffect(() => {
    nowPlaying.set(playing)
    return () => nowPlaying.set(false)
  }, [playing])
  useEffect(() => {
    if (!gift) return
    const timer = setTimeout(() => setGifts((old) => old.slice(1)), 5000)
    return () => clearTimeout(timer)
  }, [gift])
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setLineIndex((index) => (index + 1) % LIVE_LINES.length), 4000)
    return () => clearInterval(timer)
  }, [running])

  // CC와 해설은 이 방송을 보는 동안만 바꾼다. 처음 값은 저장된 설정이고, 바꿔도 설정을 덮어쓰지 않는다(#153 완료 기준 2).
  useEffect(() => remote.setCaptions(support.captions), [remote, support.captions])
  useEffect(() => remote.setDescription(support.description), [remote, support.description])
  const wantsCaptions = usePlayerState(remote, (state) => state.captionsOn)
  const heard = useLiveCaptions(video, element, wantsCaptions && playing)
  const captioned = hasCaptions(video) || heard.found
  const captionsOn = captioned && wantsCaptions
  const kind = useCaptionKind(remote)
  const soundOnly = heard.found && !heard.talk // 소리 자막만 있는 방송에서 '대사만'을 따르면 CC를 켜도 아무것도 나오지 않는다
  const withSounds = showsSounds(kind) || soundOnly
  const shown = useShownCues(heard.cues)
  const cues = useCues(remote, shown)
  const [spot, setSpot] = useState<Spot | null>(null) // 옮긴 자막의 자리. 이 방송을 보는 동안만 둔다
  const describable = hasDescription(video) || described === 'found'
  const descriptionOn = useDescribedSource(video, remote, element, describable)
  const line = hasCaptions(video) ? LIVE_LINES[lineIndex] : null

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
  // 진짜 방송의 해설은 영상 소리에 섞여 있어 따로 다시 들려줄 것이 없다. 예시에서만 보인다(#93).
  const replay = element ? undefined : () => speak(LIVE_SCENE)
  useVoiceCommands(support.visual ? [
    { phrase: '새 채팅 듣기', run: () => speak(chatsText()) },
    ...(replay && hasDescription(video) ? [{ phrase: '해설 다시 듣기', run: replay }] : []),
    { phrase: playing ? '멈춰 줘' : '재생해 줘', run: remote.toggle },
  ] : [])

  const player = (
    <PlayerFrame
      label="라이브 플레이어"
      player={remote}
      live
      screen={element ? <VideoScreen element={element} /> : <div className="video-screen sample-screen"><Picture video={video} /></div>}
      video={element}
      status={
        <Retry status={failed ? 'failed' : waiting ? 'loading' : 'ready'} text="방송을 재생할 수 없습니다." loading="방송을 불러오고 있습니다." onRetry={() => void remote.play()} goTo={playerOf} className="player-failed">
          {waiting && <span role="status" className="spinner"><span className="sr-only">불러오는 중</span></span>}
        </Retry>
      }
      overlay={
        <>
          {!element && descriptionOn && playing && <div className="player-cards"><div className="player-card"><b>장면 해설</b>{LIVE_SCENE}</div></div>}
          {element && captionsOn && withSounds && <FlyingWord cues={shown} player={remote} element={element} />}
          {element && captionsOn && withSounds && <MusicBars cues={shown} player={remote} element={element} busy={{ left: false, right: spot !== null }} />}
          {spot && captionsOn && <ResetSpot onReset={() => setSpot(null)} />}
          {/* 낭독기에는 받을 때 한 번 알렸고, 내용은 채팅 목록에도 있다 */}
          {gift && (
            <div key={gift.id} className="gift" aria-hidden="true" style={{ '--tier': tierOf(gift.amount!).back, '--on-tier': tierOf(gift.amount!).text } as CSSProperties}>
              <b>{gift.name === '나' ? '내가' : `${gift.name}님이`} {won(gift.amount!)}을 후원했습니다</b>
              {gift.text && <p>{gift.text}</p>}
            </div>
          )}
        </>
      }
      captions={captionsOn && (
        <CaptionBox spot={spot} onMove={setSpot}>
          {line?.answer && <span className="question"><b>답하는 질문</b> {LIVE_QUESTION}</span>}
          {line?.sound && withSounds && <span className="sound">[{line.text}]</span>}
          {line && !line.sound && showsSpeech(kind) && <span className="speech">{withSounds && <b>진행자: </b>}{line.text}</span>}
          {cues.filter((cue) => (isSound(cue) ? withSounds : showsSpeech(kind)) && !inBars(cue, shown)).map((cue) => (
            <CaptionLine key={cue.id} cue={cue} player={remote} letterByLetter={false} withSpeaker={false} />
          ))}
        </CaptionBox>
      )}
      time={<><span className="live-dot" aria-hidden="true" />라이브</>}
      options={
        <>
          <PlayerButton text="CC" label="실시간 자막 CC" shortcut={tipOf('captions')} pressed={captionsOn} disabled={!captioned} onClick={toggleCaptions} />
          <PlayerButton text="AD" label="장면 해설 AD, 장면을 말로 설명" shortcut={tipOf('description')} pressed={descriptionOn} disabled={!describable} onClick={toggleDescription} />
        </>
      }
      captionsOn={captionsOn}
      onToggleCaptions={toggleCaptions}
      descriptionOn={descriptionOn}
      onToggleDescription={toggleDescription}
      hasCaptions={captioned}
      soundOnly={soundOnly && !hasCaptions(video)}
      hasDescription={describable}
      theater={theater}
      onToggleTheater={toggleTheater}
      path={pathOf(video)}
    />
  )
  const title = <h1 ref={titleRef} tabIndex={-1} className="video-title">{video.title}</h1>
  // 보냈으면 참을 돌려준다. 보내지 못한 글은 ChatForm이 입력칸에 되돌린다.
  async function sendText(text: string) {
    setProblem('')
    try {
      await send(text)
      unsent.set({ account: '', liveId: '', text: '' })
      announce('채팅을 보냈습니다.')
      return true
    } catch (error) {
      const expired = error instanceof ApiError && error.status === 401
      setProblem(`${reasonOf(error)}${expired ? ' 다시 로그인하면 쓴 글이 그대로 있습니다.' : ''}`)
      if (expired) {
        // 로그아웃되면 입력칸이 로그인 버튼으로 바뀐다. 글은 적어 두고 초점은 그 버튼으로 옮긴다. 알리는 일은 AppLayout이 한다.
        unsent.set({ account: session.get()?.account ?? '', liveId: video.video_id, text })
        onFailure(error)
        requestAnimationFrame(() => document.querySelector<HTMLElement>('.chat-write .button')?.focus())
      } else announce(reasonOf(error))
      return false
    }
  }
  const toastDonated = (amount: number) => toast(`${won(amount)}을 후원했습니다. 시연이라 실제로 결제되지 않았습니다.`)
  async function donateNow(amount: number, text: string) {
    setProblem('')
    setGiving(true)
    // 창이 닫히며 초점이 [후원하기]로 돌아간 다음에 결과를 알린다. 먼저 알리면 화면 낭독기가 버튼만 읽고 건너뛴다(#193).
    const focused = new Promise((done) => setTimeout(done, AFTER_FOCUS))
    try {
      if (USE_SAMPLE) add({ name: '나', text, amount, at: Date.now() })
      else await sendGift(amount, text)
      await focused
      toastDonated(amount)
    } catch (error) {
      await focused
      onFailure(error)
      // 답을 받지 못했거나 서버가 도중에 멈췄으면 이미 후원됐을 수도 있다
      const reason = error instanceof ApiError && error.status < 500 ? reasonOf(error) : '후원이 됐는지 확인하지 못했습니다. 다시 보내기 전에 채팅을 확인해 주세요.'
      setProblem(`${reason}${text && ` 함께 쓴 말: ${text}`}`)
      announce(reason)
    } finally {
      setGiving(false)
    }
  }
  const { account, liveId, text: unsentText } = unsent.get()
  const draft = liveId === video.video_id && account === session.get()?.account ? unsentText : ''
  const notes = (
    <>
      {link !== 'on' && <p className="chat-note">{link === 'off' ? '채팅 연결이 끊겼습니다. 다시 연결하고 있습니다.' : '방송이 끝났습니다.'}</p>}
      <p id="chat-problem" className="chat-note">{problem}</p>
    </>
  )
  const write = signedIn ? (
    <ChatForm inputRef={chatRef} draft={draft} emojiOpen={emojiOpen} onEmoji={() => setEmojiOpen(!emojiOpen)} onSend={sendText} />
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
  const donate = () => member('후원하려면', () => {
    if (giving) return toast('후원을 보내고 있습니다. 잠시만 기다려 주세요.')
    setDonating(true)
  })
  const Donate = support.visual ? VisualDonateDialog : DonateDialog
  const donateDialog = donating && (
    <Donate
      channel={video.channel.name}
      onClose={() => setDonating(false)}
      onDonate={(amount, text) => void donateNow(amount, text)}
    />
  )

  const reactions = useReactions(video)
  const subscribers = useSubscriberText(video.channel.name, video.channel)
  const owner = (
    <div className="owner">
      <Link to={channelPath(video.channel.name)}><ChannelAvatar name={video.channel.name} /><span><b>{video.channel.name}</b>{subscribers && <small>{subscribers}</small>}</span></Link>
      <SubscribeButton channel={video.channel.name} id={video.channel.id} />
      <div className="actions"><Actions video={video} reactions={reactions} /></div>
    </div>
  )
  const description = <Description video={video} foldable heading={headingOf(video)} />
  const { data: lives } = useLives()
  const others = lives.filter((live) => live.video_id !== video.video_id)
  if (support.visual) {
    // 시청 화면과 같은 차례: 제목, 플레이어, 듣기 버튼, 채팅과 후원, 채널과 설명, 다른 라이브
    return (
      <div className={`page visual-watch${theater ? ' theater' : ''}`}>
        {title}
        {player}
        <HeldNotices />
        <div className={replay ? 'big-buttons two' : 'big-buttons'}>
          {describable && <button type="button" className="big" onClick={toggleDescription}><Icon name={descriptionOn ? 'sound' : 'muted'} />해설 {descriptionOn ? '끄기' : '켜기'}</button>}
          {replay && <button type="button" className="big" disabled={!hasDescription(video)} onClick={replay}><Icon name="back" />해설 다시 듣기</button>}
          <ListenButton label="새 채팅 듣기" text={chatsText} />
        </div>
        <section className="chat" aria-label="실시간 채팅">
          <h2>실시간 채팅</h2>
          {notes}
          <div className="chat-write">
            {write}
            <Reactions flowing={false} />
            <button type="button" className="button" aria-disabled={giving || undefined} onClick={donate}><Icon name="money" />후원하기</button>
          </div>
          {emojiPicker}
          <div className="setting"><span>새 후원 읽어 주기</span><Switch label="새 후원 읽어 주기" checked={support.giftAloud} onChange={() => toggle('giftAloud')} /></div>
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
          {notes}
          <div className="chat-write">
            {write}
            <button type="button" className="icon-button filled" aria-label="후원하기" data-tip="후원하기" aria-disabled={giving || undefined} onClick={donate}><Icon name="money" /></button>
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
        {hasCaptions(video) && <section className="past-captions" aria-label="지난 자막">
          <button type="button" className="button" aria-expanded={pastOpen} onClick={() => setPastOpen(!pastOpen)}>
            <Icon name="text" />{pastOpen ? '지난 자막 닫기' : '지난 자막 보기'}
          </button>
          {pastOpen && (
            <div className="past" tabIndex={0} role="region" aria-label="지난 자막 목록">
              {LIVE_LINES.slice(0, lineIndex + 1).map((past, index) => <p key={index}>{past.sound ? `[${past.text}]` : past.text}</p>)}
            </div>
          )}
        </section>}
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
                <button type="button" onClick={() => { close(); toggle('giftAloud'); toast(support.giftAloud ? '새 후원을 화면 낭독기로 읽지 않습니다.' : '새 후원을 화면 낭독기로 읽어 줍니다.') }}><Icon name="sound" />{support.giftAloud ? '화면 낭독기로 후원 읽지 않기' : '화면 낭독기로 후원 읽기'}</button>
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
  const lastTop = useRef(0)
  useEffect(() => {
    if (atEnd.current || chats.at(-1)?.name === '나') ref.current!.scrollTop = ref.current!.scrollHeight
    lastTop.current = ref.current!.scrollTop
  }, [chats.length, chats.at(-1)?.id])
  return (
    <div
      ref={ref}
      className="chat-list"
      style={{ overflowAnchor: 'none' }} // 맨 아래를 따라가는 동안에는 브라우저가 스크롤 자리를 되돌리지 않게 한다. 지난 채팅을 읽을 때만 켠다(onScroll)
      tabIndex={0}
      role="region"
      aria-label="채팅 목록"
      onScroll={(event) => {
        const { scrollTop, scrollHeight, clientHeight } = event.currentTarget
        // 채팅이 몰리면 맨 아래로 옮긴 직후에 또 길어진다. 사람이 위로 올렸을 때만 멈춘다.
        if (scrollHeight - scrollTop - clientHeight < 24) atEnd.current = true
        else if (scrollTop < lastTop.current) atEnd.current = false
        lastTop.current = scrollTop
        event.currentTarget.style.overflowAnchor = atEnd.current ? 'none' : 'auto'
      }}
    >
      {chats.map((chat, index) => (chat.amount ? (
        <div key={chat.id ?? index} className="donation" style={{ '--tier': tierOf(chat.amount).back, '--on-tier': tierOf(chat.amount).text } as CSSProperties}>
          <p>{who(chat, index, <><Avatar name={chat.name} /><span><b>{chat.name}</b><strong>{won(chat.amount)} 후원</strong></span></>)}</p>
          {chat.text && <p>{chat.text}</p>}
        </div>
      ) : (
        <p key={chat.id ?? index} className="chat-line">{who(chat, index, <><Avatar name={chat.name} /><b>{chat.name}</b></>)} <span>{chat.text}</span></p>
      )))}
    </div>
  )
}

// 이모티콘 버튼은 유튜브처럼 입력칸 안 오른쪽 끝에 둔다
function ChatForm({ inputRef, draft, emojiOpen, onEmoji, onSend }: { inputRef: RefObject<HTMLInputElement | null>; draft: string; emojiOpen: boolean; onEmoji: () => void; onSend: (text: string) => Promise<boolean> }) {
  const { support } = useSupport()
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = String(new FormData(event.currentTarget).get('chat')).trim()
    if (!text) return
    event.currentTarget.reset()
    if (await onSend(text)) return
    const input = inputRef.current
    if (input) input.value = `${text} ${input.value}`.trim() // 기다리는 동안 더 쓴 글도 남긴다
  }
  return (
    <form className="write" onSubmit={submit}>
      <input ref={inputRef} name="chat" defaultValue={draft} maxLength={200} aria-label="채팅 쓰기" aria-describedby="chat-problem" placeholder="채팅…" autoComplete="off" />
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
