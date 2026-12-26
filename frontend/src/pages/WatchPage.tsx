import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { announce } from '../a11y/announce'
import { speak, stopSpeaking } from '../a11y/speech'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import { useIsMobile } from '../app/useIsMobile'
import { useMember } from '../app/useMember'
import { spokenTime, viewsOf } from '../data/format'
import { nextOf } from '../data/recommend'
import { USE_SAMPLE } from '../data/api'
import { COMMENTS, LIVES, SCRIPT } from '../data/sample'
import { channelPath, hasDescription, pathOf, type Video } from '../data/types'
import { useVideo, useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { CaptionToggles } from '../features/player/PlayerFrame'
import Transcript from '../features/player/Transcript'
import { usePlayer } from '../features/player/usePlayer'
import { usePlayerState } from '../features/player/usePlayerState'
import WatchPlayer from '../features/player/WatchPlayer'
import { useCaptions } from '../features/sound/useCaptions'
import { Thumbnail, VideoGrid } from '../features/videos/cards'
import Description from '../features/videos/Description'
import ListStatus from '../features/videos/ListStatus'
import SubscribeButton from '../features/videos/SubscribeButton'
import Avatar from '../shared/Avatar'
import Icon from '../shared/Icon'
import NotFoundPage from './NotFoundPage'

export default function WatchPage() {
  const { videoId = '' } = useParams()
  return <FindVideo key={videoId} id={videoId} /> // 다른 영상으로 가면 재생 상태를 새로 시작한다
}

function FindVideo({ id }: { id: string }) {
  const { video, status, retry } = useVideo(id)
  // 주소를 직접 열었을 때는 저절로 재생하지 않는다. 영상 정보를 기다리는 동안 키를 눌러도 마찬가지다.
  const [autoplay] = useState(() => navigator.userActivation?.hasBeenActive ?? false)
  if (status === 'loading') return <Message title="영상을 불러오고 있습니다" />
  if (status === 'failed') return <Message title="영상을 불러오지 못했습니다" onRetry={retry} />
  if (!video || video.live) return <NotFoundPage title="영상을 찾을 수 없습니다" text="삭제되었거나 공개되지 않은 영상입니다." />
  return <Watch video={video} autoplay={autoplay} />
}

function Message({ title, onRetry }: { title: string; onRetry?: () => void }) {
  const titleRef = usePage(title)
  return (
    <div className="page">
      <h1 ref={titleRef} tabIndex={-1} role={onRetry ? undefined : 'status'}>{title}</h1>
      {onRetry && (
        <>
          <p>인터넷 연결을 확인하고 다시 시도해 주세요.</p>
          <button type="button" className="button primary" onClick={onRetry}>다시 시도</button>
        </>
      )}
    </div>
  )
}

// 마이크로 장면을 묻는 기능의 예시. 할지 말지는 아직 정하지 않았다(확정 필요)
const QUESTION = '지금 무슨 색 옷이야?'
const ANSWER = '파란 앞치마에 흰 셔츠를 입고 있습니다.'

function Watch({ video, autoplay }: { video: Video; autoplay: boolean }) {
  const titleRef = usePage(video.title)
  const mobile = useIsMobile()
  const { support, toggleVisualOption } = useSupport()
  const { dialog, soon } = useApp()
  const { notice, setNotice, watch } = useViewer()
  const [answering, setAnswering] = useState(false)
  const { player: remote, element } = usePlayer(video, autoplay, answering || dialog === 'mic')
  const time = usePlayerState(remote, (state) => Math.floor(state.currentMs / 1000))
  const playing = !usePlayerState(remote, (state) => state.paused)
  const muted = usePlayerState(remote, (state) => state.muted)
  const captions = useCaptions(video)
  const hasCues = captions.status === 'ready'
  const captionsOn = usePlayerState(remote, (state) => state.captionsOn) && hasCues
  const descriptionOn = usePlayerState(remote, (state) => state.descriptionOn) && hasDescription(video)
  const [scriptOpen, setScriptOpen] = useState(true)
  const [theater, setTheater] = useState(false)
  const resumeRef = useRef<HTMLButtonElement>(null)

  // 청각 지원을 켠 사람에게는 자막이, 시각 지원을 켠 사람에게는 해설이 처음부터 나온다.
  // 지원을 끄고 있어도 이 영상에서만 CC와 AD 버튼으로 켤 수 있다.
  useEffect(() => remote.setCaptions(support.hearing), [remote, support.hearing])
  const described = support.visual && support.description
  useEffect(() => remote.setDescription(described), [remote, described])

  // 보기 시작하면 시청 기록에 남는다. 홈의 추천이 이 기록으로 바뀐다.
  useEffect(() => {
    if (playing) watch(video)
  }, [playing, video, watch])

  // 해설이 시작되는 시각이 되면 읽는다
  const speaking = descriptionOn && playing && !answering && dialog === null && !muted
  useEffect(() => {
    const line = SCRIPT.find((item) => item.cueType === 'description' && item.startMs === time * 1000)
    if (speaking && line) speak(line.text)
  }, [speaking, time])

  function toggleDescription() {
    remote.setDescription(!descriptionOn)
    if (support.visual && support.description === descriptionOn) toggleVisualOption('description', true)
    if (descriptionOn) stopSpeaking()
    announce(descriptionOn ? '음성 해설을 껐습니다.' : '음성 해설을 켰습니다.')
  }
  function retryCaptions() {
    titleRef.current?.focus() // 누른 버튼이 사라진다
    captions.retry()
    announce('자막을 다시 받고 있습니다.')
  }
  function skip(seconds: number) {
    remote.seekBy(seconds * 1000)
    announce(`10초 ${seconds < 0 ? '뒤로' : '앞으로'} 이동했습니다. ${spokenTime(Math.max(0, time + seconds))}.`)
  }
  function resume() {
    stopSpeaking()
    setAnswering(false)
    void remote.play()
  }
  function ask() {
    setAnswering(true)
    requestAnimationFrame(() => resumeRef.current?.focus())
    speak(ANSWER, resume)
  }
  useVoiceCommands([...(USE_SAMPLE ? [{ phrase: QUESTION, run: ask }] : []), { phrase: '10초 뒤로', run: () => skip(-10) }])

  const { videos } = useVideos()
  const navigate = useNavigate()
  const { next: nextVideos, previous } = nextOf(videos, video)
  const go = (to: Video | undefined) => to && (() => { navigate(pathOf(to)) })
  const player = (
    <WatchPlayer
      video={video}
      player={remote}
      element={element}
      onMove={{ previous: go(previous), next: go(nextVideos[0]) }}
      answering={answering}
      cues={captions.cues}
      hasCues={hasCues}
      noCaptions={captions.status === 'empty' || captions.status === 'missing'}
      captionsOn={captionsOn}
      onToggleCaptions={() => remote.setCaptions(!captionsOn)}
      descriptionOn={descriptionOn}
      onToggleDescription={toggleDescription}
      scriptOpen={scriptOpen}
      onToggleScript={() => setScriptOpen(!scriptOpen)}
      theater={theater}
      onToggleTheater={() => setTheater(!theater)}
    />
  )
  const title = <h1 ref={titleRef} tabIndex={-1} className="video-title">{video.title}</h1>
  const script = support.hearing && hasCues && scriptOpen && (
    <Transcript cues={captions.cues} player={remote} onSeek={(ms) => { remote.seekTo(ms); void remote.play() }} onClose={() => setScriptOpen(false)} />
  )
  const answer = answering && (
    <section className="answer" aria-label="장면 질문">
      <b>내 질문</b><p>“{QUESTION}”</p>
      <b>답</b><p>{ANSWER}</p>
      <button ref={resumeRef} type="button" className="button primary" onClick={resume}>영상 이어서 재생</button>
    </section>
  )
  const noCues = captions.status === 'empty' || captions.status === 'missing' || captions.status === 'failed'
  const missing = (support.hearing && noCues) || (support.visual && !hasDescription(video))
  const making = (status: Video['tracks']['captions']) => status === 'queued' || status === 'processing'
  const credit = captionsOn && captions.credit && <p className="sub">{captions.credit}</p>
  const missingNote = missing && (
    // 올린 직후라 만드는 중이거나, 아직 만들기를 시작하지 않은 영상
    <p className="box">
      {support.visual && !hasDescription(video) && (making(video.tracks.description) ? '음성 해설을 만들고 있습니다. ' : '음성 해설이 아직 없습니다. ')}
      {support.hearing && captions.status === 'missing' && (making(video.tracks.captions) ? '자막을 만들고 있습니다.' : '자막이 아직 없습니다.')}
      {support.hearing && captions.status === 'empty' && '이 영상에는 자막으로 보여 줄 말이나 효과음이 없습니다.'}
      {support.hearing && captions.status === 'failed' && <>자막을 불러오지 못했습니다. <button type="button" className="button" onClick={retryCaptions}>자막 다시 받기</button></>}
    </p>
  )

  if (support.visual) {
    return (
      <>
        {player}
        <div className="page">
          {answer}
          {!playing && !answering && notice !== 'read' && (
            // 시청 중에는 알림을 모아 두고, 멈추면 보여 준다
            <div className="held-notice">
              <Icon name="bell" />
              <span><b>모아 둔 알림 1개</b> 집밥연구소 라이브가 시작됐습니다.</span>
              <Link to={pathOf(LIVES[0])} className="button primary" onClick={() => setNotice('read')}>라이브로 이동</Link>
            </div>
          )}
          {title}
          <p className="sub">{video.channel.name}</p>
          {credit}
          {missingNote}
          <div className="big-buttons five">
            <button type="button" className="big" onClick={() => skip(-10)}><Icon name="back" />10초 뒤로</button>
            <button type="button" className="big primary" onClick={() => { setAnswering(false); remote.toggle() }}>
              <Icon name={playing ? 'pause' : 'play'} />{playing ? '멈춤' : '재생'}
            </button>
            <button type="button" className="big" onClick={() => skip(10)}><Icon name="forward" />10초 앞으로</button>
            <button type="button" className="big" disabled={!hasDescription(video)} onClick={toggleDescription}>
              <Icon name="sound" />{descriptionOn ? '해설 켜짐' : '해설 꺼짐'}
            </button>
            <button
              type="button"
              className="big"
              disabled={!hasDescription(video)}
              onClick={() => speak(SCRIPT.findLast((line) => line.cueType === 'description' && line.startMs <= time * 1000)?.text ?? '아직 나온 해설이 없습니다.')}
            >
              <Icon name="back" />해설 다시 듣기
            </button>
          </div>
          {script}
          <details className="more">
            <summary>더 보기 <span>설명 · 댓글 · 채널 · 좋아요</span></summary>
            <details name="more"><summary>설명</summary><Description video={video} /><p className="sub">{viewsOf(video)}</p></details>
            <details name="more"><summary>댓글</summary><Comments /></details>
            <details name="more">
              <summary>채널 <span>{video.channel.name}</span></summary>
              <div className="row"><Link to={channelPath(video.channel.name)} className="button">채널 열기</Link><SubscribeButton channel={video.channel.name} /></div>
            </details>
            <details name="more"><summary>좋아요 · 공유 · 저장</summary><div className="row"><Actions video={video} /></div></details>
            <details name="more">
              <summary>해설과 자막</summary>
              <p>해설과 자막은 AI가 만듭니다. 틀린 곳이 있으면 알려 주세요.</p>
              <button type="button" className="button" onClick={() => soon('틀린 해설·자막 알리기')}>틀린 해설·자막 알리기</button>
            </details>
          </details>
          <h2>다음 영상</h2>
          <ListStatus />
          <VideoGrid videos={nextVideos.slice(0, 4)} />
        </div>
      </>
    )
  }

  const info = (
    <>
      {title}
      <div className="owner">
        <Avatar name={video.channel.name} />
        <Link to={channelPath(video.channel.name)}><b>{video.channel.name}</b>{USE_SAMPLE && <small>구독자 2.4만명</small>}</Link>
        <SubscribeButton channel={video.channel.name} />
        <div className="actions"><Actions video={video} /></div>
      </div>
      <div className="box"><b>{viewsOf(video)}</b><Description video={video} foldable /></div>
      {credit}
      {missingNote}
      <h2>댓글</h2>
      <Comments />
    </>
  )
  const next = (
    <>
      <h2>다음 영상</h2>
      <ListStatus />
      <ul role="list" className="next-list">
        {nextVideos.map((item) => (
          <li key={item.video_id}>
            <Link to={pathOf(item)}><Thumbnail video={item} /><span><b>{item.title}</b><small>{item.channel.name}</small><small>{viewsOf(item)}</small></span></Link>
          </li>
        ))}
      </ul>
    </>
  )
  const banner = notice === 'new' && (
    <div className="banner">
      <p>구독한 집밥연구소 라이브가 시작됐습니다.</p>
      <Link to={pathOf(LIVES[0])} className="button primary" onClick={() => setNotice('read')}>보러 가기</Link>
      <button type="button" className="button" onClick={() => { setNotice('dismissed'); titleRef.current?.focus() }}>알림 닫기</button>
    </div>
  )

  // 청각 지원은 영상 옆에 대본을 둔다. 극장 모드에서는 영상이 다시 화면 폭을 다 쓴다.
  const beside = support.hearing && !mobile && !theater
  return (
    <>
      {banner}
      {!beside && <div className={theater ? 'theater' : undefined}>{player}</div>}
      <div className="page">
        {mobile && support.hearing && hasCues && (
          <div className="row caption-toggles">
            {captionsOn && <CaptionToggles className="toggle" cues={captions.cues} />}
            {!scriptOpen && <button type="button" className="toggle" onClick={() => setScriptOpen(true)}>대본 열기</button>}
          </div>
        )}
        {mobile && script}
        <div className="columns">
          <div>{beside && player}{answer}{info}</div>
          <div>{!mobile && script}{next}</div>
        </div>
      </div>
    </>
  )
}

function Actions({ video }: { video: Video }) {
  const { saved, toggle } = useViewer()
  const { openVideoMenu, soon, toast } = useApp()
  const member = useMember()
  const [liked, setLiked] = useState(false)
  const isSaved = saved.includes(video.video_id)
  return (
    <>
      <button type="button" className="button" aria-pressed={liked} onClick={() => member('좋아요를 누르려면', () => setLiked(!liked))}>좋아요</button>
      <button type="button" className="button" onClick={() => soon('공유')}>공유</button>
      <button
        type="button"
        className="button"
        aria-pressed={isSaved}
        onClick={() => member('영상을 담아 두려면', () => {
          toggle('saved', video.video_id)
          toast(isSaved ? '나중에 볼 영상에서 뺐습니다.' : '나중에 볼 영상에 담았습니다.')
        })}
      >
        저장
      </button>
      <button type="button" className="icon-button filled" aria-label="이 영상 더보기" onClick={() => openVideoMenu(video)}><Icon name="more" /></button>
    </>
  )
}

function Comments() {
  const { signedIn } = useViewer()
  const member = useMember()
  const [comments, setComments] = useState(COMMENTS)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = String(new FormData(event.currentTarget).get('comment')).trim()
    if (!text) return
    event.currentTarget.reset()
    setComments([...comments, { name: '나', when: '방금', text }])
    announce('댓글을 올렸습니다.')
  }
  return (
    <>
      {signedIn ? (
        <form className="write" onSubmit={submit}>
          <input name="comment" aria-label="댓글 쓰기" placeholder="댓글 쓰기" autoComplete="off" />
          <button type="submit" className="button primary">올리기</button>
        </form>
      ) : (
        // 다 쓴 뒤에 막히지 않게, 쓰기 전에 로그인을 안내한다
        <button type="button" className="button" onClick={() => member('댓글을 쓰려면', () => {})}>로그인하고 댓글 쓰기</button>
      )}
      {comments.length === 0 && <p>아직 댓글이 없습니다.</p>}
      <ul role="list">
        {comments.map((comment, index) => (
          <li key={index} className="comment">
            <Avatar name={comment.name} />
            <div><b>{comment.name}</b> <small>{comment.when}</small><p>{comment.text}</p></div>
          </li>
        ))}
      </ul>
    </>
  )
}
