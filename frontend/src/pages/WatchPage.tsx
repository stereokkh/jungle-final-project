import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { announce } from '../a11y/announce'
import { speak, stopSpeaking } from '../a11y/speech'
import { useSupport } from '../a11y/support'
import { focusNextTitle, usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import HeldNotices from '../app/HeldNotices'
import { stepsToList } from '../app/trail'
import { useReactions, useSubscriberText, useViewCount } from '../data/community'
import { headingOf, spokenTime } from '../data/format'
import { canMake, progressOf, useMadeTracks } from '../data/making'
import { nextOf } from '../data/recommend'
import { USE_SAMPLE } from '../data/api'
import { LATE_NOTICE, SCRIPT } from '../data/sample'
import { arrive } from '../data/notices'
import { chaptersOf } from '../data/chapters'
import { channelPath, hasCaptions, hasDescription, pathOf, type Video } from '../data/types'
import { useVideo, useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { aroundInQueue, mini, nowPlaying, queue, watching } from '../features/player/mini'
import QueuePanel from '../features/player/QueuePanel'
import { startOf, useKeepPosition } from '../features/player/useKeepPosition'
import ChapterList from '../features/player/ChapterList'
import Transcript from '../features/player/Transcript'
import { usePlayer } from '../features/player/usePlayer'
import { usePlayerState } from '../features/player/usePlayerState'
import WatchPlayer, { MakeButton } from '../features/player/WatchPlayer'
import { useCaptions } from '../features/sound/useCaptions'
import { useTheater } from '../features/player/theater'
import Actions from '../features/videos/Actions'
import { CompactCard, NumberedList } from '../features/videos/cards'
import Comments from '../features/comments/Comments'
import VisualComments from '../features/comments/VisualComments'
import Description from '../features/videos/Description'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import ListStatus from '../features/videos/ListStatus'
import ShowMore from '../features/videos/ShowMore'
import SubscribeButton from '../features/videos/SubscribeButton'
import ListenButton from '../features/voice/ListenButton'
import Avatar from '../shared/Avatar'
import ChipRow from '../shared/ChipRow'
import Icon from '../shared/Icon'
import { useSwap } from '../shared/motion'
import { WatchSkeleton } from '../shared/Skeleton'
import NotFoundPage from './NotFoundPage'

// embed는 다른 사이트에 붙인 화면이다(/embed/…). 우클릭 메뉴의 [소스 코드 복사]가 이 주소를 준다. 플레이어만 보여 준다.
export default function WatchPage({ embed = false }: { embed?: boolean }) {
  const { videoId = '' } = useParams()
  return <FindVideo key={videoId} id={videoId} embed={embed} /> // 다른 영상으로 가면 재생 상태를 새로 시작한다
}

function FindVideo({ id, embed }: { id: string; embed: boolean }) {
  const { video, status, problem, retry } = useVideo(id)
  const { support } = useSupport()
  const { state } = useLocation()
  // 주소를 직접 열었을 때는 저절로 재생하지 않는다. 영상 정보를 기다리는 동안 키를 눌러도 마찬가지다.
  // 시각 지원에서는 카드를 눌러 들어와도 저절로 재생하지 않는다. 화면 낭독기가 제목을 읽는 동안 영상 소리와 해설이 겹치기 때문이다
  // (KWCAG 5.4.2, 팀 접근성 기준 6장). "1번 재생"처럼 말로 재생을 요청했을 때만 바로 재생한다(state.play).
  // 기본 화면에서도 키보드나 화면 낭독기로 카드를 열었으면 같은 까닭으로 기다린다(state.wait, VideoLink).
  const [autoplay] = useState(() => (navigator.userActivation?.hasBeenActive ?? false) && (support.visual ? state?.play === true : !state?.wait))
  if (status === 'loading') return <Loading />
  if (status === 'failed') return <Message title="영상을 불러오지 못했습니다" text={problem} onRetry={retry} />
  if (!video || video.live) return <NotFoundPage title="영상을 찾을 수 없습니다" text="삭제되었거나 공개되지 않은 영상입니다." />
  return <Watch video={video} autoplay={autoplay && !embed} embed={embed} />
}

export function Loading({ title = '영상을 불러오고 있습니다' }) {
  const titleRef = usePage(title, { moveFocus: false }) // 영상이 오면 시청 화면의 제목으로 한 번만 옮긴다
  const { support } = useSupport()
  return (
    <>
      <div className={support.visual ? 'page' : undefined}><h1 ref={titleRef} tabIndex={-1} role="status" className={support.visual ? undefined : 'sr-only'}>{title}</h1></div>
      {!support.visual && <WatchSkeleton />}
    </>
  )
}

export function Message({ title, text, onRetry }: { title: string; text?: string; onRetry: () => void }) {
  const titleRef = usePage(title)
  return (
    <div className="page">
      <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
      <p>{text}</p>
      <button type="button" className="button primary" onClick={() => { focusNextTitle(); announce('다시 불러오고 있습니다.', { readOnly: true }); onRetry() }}>다시 시도</button>
    </div>
  )
}

// 마이크로 장면을 묻는 기능의 예시. 할지 말지는 아직 정하지 않았다(확정 필요)
const QUESTION = '지금 무슨 색 옷이야?'
const ANSWER = '파란 앞치마에 흰 셔츠를 입고 있습니다.'

function Watch({ video: found, autoplay, embed }: { video: Video; autoplay: boolean; embed: boolean }) {
  const video = useMadeTracks(found)
  const { support, toggle } = useSupport()
  // 다른 화면에서 영상을 열면 유튜브처럼 초점을 플레이어에 둔다. 플레이어 이름에 영상 제목이 있어 화면 낭독기가 제목을 읽고,
  // 다음 Tab이 재생 위치, 재생 버튼으로 간다. 기본 화면은 제목(h1)이 플레이어 아래에 있어서 제목에 두면 Tab이 채널로 넘어갔다.
  // 시각 지원 화면은 제목이 플레이어 위에 있어 제목 다음 Tab이 바로 플레이어이므로 그대로 둔다.
  const titleRef = usePage(video.title, { focusTarget: support.visual ? undefined : () => document.querySelector<HTMLElement>('main section.player') })
  const { dialog } = useApp()
  const { positions, watch } = useViewer()
  const [answering, setAnswering] = useState(false)
  const { player: remote, element, taken } = usePlayer(found, autoplay, answering || dialog === 'mic', !support.visual)
  const time = usePlayerState(remote, (state) => Math.floor(state.currentMs / 1000))
  const playing = !usePlayerState(remote, (state) => state.paused)
  const muted = usePlayerState(remote, (state) => state.muted)
  const reactions = useReactions(found)
  const views = useViewCount(found, playing)
  const captions = useCaptions(video)
  const hasCues = captions.status === 'ready'
  const captionsOn = usePlayerState(remote, (state) => state.captionsOn) && hasCues
  const descriptionOn = usePlayerState(remote, (state) => state.descriptionOn) && hasDescription(video)
  const [panel, setPanel] = useState<'script' | 'chapters' | null>(null) // 오른쪽에 펼친 것
  const chapters = useMemo(() => chaptersOf(video), [video])
  const [theater, toggleTheater] = useTheater()
  const resumeRef = useRef<HTMLButtonElement>(null)

  // 주소에 적힌 시각(?t=초)이나 마지막으로 보던 곳부터 시작한다
  const [params] = useSearchParams()
  // 서버의 시청 기록은 영상보다 늦게 올 수 있다. 그때는 아직 재생하거나 옮기지 않았을 때만 그곳으로 간다.
  const start = (Number(params.get('t')) * 1000) || startOf(found, positions[found.video_id])
  const [resumed, setResumed] = useState<string | null>(null) // 이어 보기 안내
  const closeResumed = useCallback(() => setResumed(null), [])
  function restart() {
    setResumed(null)
    remote.seekTo(0)
    void remote.play()
  }
  // 다른 곳으로 옮기면 안내가 틀린 말이 되므로 지운다
  useEffect(() => remote.on('seek', ({ currentMs }) => { if (Math.abs(currentMs - (placed.current ?? currentMs)) > 1000) setResumed(null) }), [remote])
  const placed = useRef<number | null>(null) // 이 화면이 맞춰 둔 위치
  useEffect(() => () => { placed.current = null }, [remote])
  useEffect(() => {
    const untouched = placed.current === null || (remote.getState().paused && remote.getCurrentMs() === placed.current)
    if (taken || !untouched) return
    if (start > 0) remote.seekTo(start)
    placed.current = remote.getCurrentMs()
    if (start === 0) return
    // 화면을 보지 않으면 중간부터 나오는 것을 알기 어려우므로 알려 준다
    if (!support.visual) return
    const text = `${spokenTime(Math.floor(start / 1000))}부터 이어서 ${autoplay ? '재생합니다' : '봅니다'}.`
    setResumed(text)
    announce(`${text}${autoplay ? '' : ' 재생을 누르면 시작합니다.'} 플레이어의 첫 버튼은 처음부터 재생입니다.`)
  }, [remote, start, taken])
  useKeepPosition(found, remote)
  useEffect(() => {
    watching.set(found)
    return () => watching.set(null)
  }, [found])

  // 새 영상은 설정 화면에 저장된 자막과 해설 값으로 시작한다. 시청 중에 CC, AD로 바꾼 값은 이 영상에만 남는다
  // 처음에는 저장된 설정을 따르고, 그 뒤에는 설정이 바뀔 때만 따른다. 소형 플레이어에서 넘겨받은 영상은 보던 동안 바꾼 값을 그대로 둔다.
  const savedCaptions = useRef<boolean | undefined>(taken ? support.captions : undefined)
  const savedDescription = useRef<boolean | undefined>(taken ? support.description : undefined)
  useEffect(() => {
    if (savedCaptions.current === support.captions) return
    savedCaptions.current = support.captions
    remote.setCaptions(support.captions)
  }, [remote, support.captions])
  useEffect(() => {
    if (savedDescription.current === support.description) return
    savedDescription.current = support.description
    remote.setDescription(support.description)
  }, [remote, support.description])

  // 보기 시작하면 시청 기록에 남는다. 홈의 추천이 이 기록으로 바뀐다.
  useEffect(() => {
    if (playing) watch(found)
  }, [playing, found, watch])

  // 보는 동안 온 알림은 모아 둔다. 알림 서버가 아직 없어서 예시 알림 하나가 온 것처럼 넣는다.
  useEffect(() => {
    nowPlaying.set(playing)
    const timer = playing && support.visual && LATE_NOTICE ? setTimeout(() => arrive(LATE_NOTICE!), 15_000) : undefined
    return () => { clearTimeout(timer); nowPlaying.set(false) }
  }, [playing, support.visual])

  // 해설이 시작되는 시각이 되면 읽는다
  const speaking = descriptionOn && playing && !answering && dialog === null && !muted
  useEffect(() => {
    const line = SCRIPT.find((item) => item.cueType === 'description' && item.startMs === time * 1000)
    if (speaking && line) speak(line.text)
  }, [speaking, time])

  // CC와 AD는 이 영상을 보는 동안만 바꾼다. 저장된 설정(설정 화면)은 덮어쓰지 않는다(#153 완료 기준 2).
  function toggleCaptions() {
    remote.setCaptions(!captionsOn)
    announce(captionsOn ? '자막을 껐습니다.' : '자막을 켰습니다.')
  }
  function retryCaptions() {
    titleRef.current?.focus() // 누른 버튼이 사라진다
    retried.current = true
    captions.retry()
    announce('자막을 다시 받고 있습니다.')
  }
  // 화면을 보지 않으면 영상 아래의 안내를 알 수 없으므로 읽어 준다(docs/ux-messages.md 3.3)
  const retried = useRef(false)
  useEffect(() => {
    if (captions.status === 'failed') announce('자막을 불러오지 못했습니다.')
    else if (captions.status === 'ready' && retried.current) announce('자막을 불러왔습니다.')
    if (captions.status !== 'loading') retried.current = false
  }, [captions.status])
  function toggleDescription() {
    remote.setDescription(!descriptionOn)
    if (descriptionOn) stopSpeaking()
    announce(descriptionOn ? '해설을 껐습니다.' : '해설을 켰습니다.')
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
  const { videos } = useVideos()
  const navigate = useNavigate()
  const { next: nextVideos, previous } = nextOf(videos, video)
  const plays = usePlayCommands(nextVideos)
  useVoiceCommands([...(USE_SAMPLE ? [{ phrase: QUESTION, run: ask }] : []), { phrase: '10초 뒤로', run: () => skip(-10) },
    { phrase: '10초 앞으로', quiet: true, run: () => skip(10) },
    ...(resumed ? [{ phrase: '처음부터 재생', quiet: true, run: restart }] : []),
    { phrase: playing ? '멈춰 줘' : '재생해 줘', run: remote.toggle },
    ...(support.visual ? [...(hasDescription(video) ? [{ phrase: '해설 다시 듣기', run: replay }, { phrase: descriptionOn ? '해설 꺼 줘' : '해설 켜 줘', quiet: true, run: toggleDescription }] : []), ...plays] : []),
  ])

  const list = queue.use()
  const inList = list && !support.visual ? aroundInQueue(list, video) : null
  const nextVideo = inList?.next ?? nextVideos[0]
  function minimize() {
    mini.set({ video: found, player: remote, element })
    const back = stepsToList()
    if (back) navigate(back)
    else navigate('/')
  }
  const go = (to: Video | undefined) => to && (() => { navigate(pathOf(to)) })
  const suggested = useMemo(() => nextVideos.slice(0, 4), [nextVideos])
  const player = (
    <WatchPlayer
      video={video}
      player={remote}
      element={element}
      nextVideo={embed ? undefined : nextVideo}
      suggested={embed ? [] : suggested}
      embed={embed}
      inList={inList?.next !== undefined}
      onMove={{ previous: go(inList?.previous ?? previous), next: go(nextVideo) }}
      onFollow={() => { if (nextVideo) navigate(pathOf(nextVideo), { state: { play: true } }) }}
      onMinimize={minimize}
      chapters={chapters}
      onOpenChapters={() => openPanel('chapters')}
      resumed={support.visual ? resumed : null}
      onRestart={restart}
      onCloseResumed={closeResumed}
      answering={answering}
      cues={captions.cues}
      hasCues={hasCues}
      noCaptions={captions.status === 'empty' || captions.status === 'missing'}
      polishing={captions.polishing === true}
      captionsOn={captionsOn}
      onToggleCaptions={toggleCaptions}
      descriptionOn={descriptionOn}
      onToggleDescription={toggleDescription}
      theater={theater}
      onToggleTheater={toggleTheater}
    />
  )
  const title = <h1 ref={titleRef} tabIndex={-1} className="video-title">{video.title}</h1>
  const seekAndPlay = useCallback((ms: number) => { remote.seekTo(ms); void remote.play() }, [remote])
  const panelRef = useRef<HTMLElement>(null)
  function openPanel(name: 'script' | 'chapters') {
    setPanel(name)
    requestAnimationFrame(() => panelRef.current?.focus())
  }
  function closePanel() {
    setPanel(null)
    titleRef.current?.focus()
  }
  const answer = answering && (
    <section className="answer" aria-label="장면 질문">
      <b>내 질문</b><p>“{QUESTION}”</p>
      <b>답</b><p>{ANSWER}</p>
      <button ref={resumeRef} type="button" className="button primary" onClick={resume}>영상 이어서 재생</button>
    </section>
  )
  // 아직 만들지 않은 영상은 플레이어의 [자막 만들기] 버튼이 알려 준다. 받지 못한 것은 다시 받을 수 있게 늘 알린다
  const note = captions.status === 'failed' ? <>자막을 불러오지 못했습니다. <button type="button" className="button" onClick={retryCaptions}>자막 다시 받기</button></>
    : !support.captions || !hasCaptions(video) ? null
    : captions.status === 'empty' ? '이 영상에는 자막으로 보여 줄 말이나 효과음이 없습니다.'
    : captions.status === 'missing' ? progressOf('captions', null)!.text : null
  const captionNote = (
    <>
      {captionsOn && captions.credit && <p className="sub">{captions.credit}</p>}
      {note && <p className="box">{note}</p>}
    </>
  )
  const subscribers = useSubscriberText(video.channel.name, video.channel)
  const owner = (
    <div className="owner">
      <Link to={channelPath(video.channel.name)}><Avatar name={video.channel.name} picture={video.channel.picture_url} /><span><b>{video.channel.name}</b>{subscribers && <small>{subscribers}</small>}</span></Link>
      <SubscribeButton channel={video.channel.name} id={video.channel.id} />
      <div className="actions"><Actions video={video} reactions={reactions} seconds={time} /></div>
    </div>
  )
  const description = (
    <Description
      video={video}
      foldable
      heading={headingOf({ ...video, view_count: views })}
      onSeek={seekAndPlay}
      footer={(hasCues || chapters.length > 0) && (
        <div className="row description-more">
          {chapters.length > 0 && <button type="button" className="button outline" onClick={() => openPanel('chapters')}><Icon name="playlist" />챕터 모두 보기</button>}
          {hasCues && <button type="button" className="button outline" onClick={() => openPanel('script')}><Icon name="text" />대본 보기</button>}
        </div>
      )}
    />
  )
  const panels = (
    <>
      {panel === 'script' && hasCues && <Transcript ref={panelRef} cues={captions.cues} player={remote} onSeek={seekAndPlay} onClose={closePanel} />}
      {panel === 'chapters' && <ChapterList ref={panelRef} video={video} chapters={chapters} time={time} onSeek={seekAndPlay} onClose={closePanel} />}
    </>
  )
  // 다시 듣는 동안에는 영상을 멈춰서 소리가 겹치지 않게 한다
  function replay() {
    const again = playing
    remote.pause()
    speak(SCRIPT.findLast((line) => line.cueType === 'description' && line.startMs <= time * 1000)?.text ?? '아직 나온 해설이 없습니다.', () => { if (again) void remote.play() })
  }

  if (embed) return <div className="embed"><h1 ref={titleRef} tabIndex={-1} className="sr-only">{video.title}</h1>{player}</div>

  if (support.visual) {
    // 한 줄로 이어진다: 제목, 재생과 해설, 듣기 버튼, 채널과 설명, 댓글, 다음 영상.
    // 읽는 순서는 제목이 먼저이고, 눈으로는 일반인 화면처럼 제목이 영상 아래에 보인다(visual.css).
    return (
      <div className={`page visual-watch${theater ? ' theater' : ''}`}>
        {title}
        {player}
        <HeldNotices />
        {answer}
        {captionNote}
        {!hasDescription(video) && !canMake(video, 'description') && <p className="box">{progressOf('description', video.tracks.description)?.text}</p>}
        <div className="big-buttons two">
          {/* 플레이어의 AD와 같은 일을 한다. AD라는 말을 모르거나 작은 글자를 읽기 어려운 사람이 찾기 쉽게 영상 아래에도 둔다 */}
          {hasDescription(video) ? (
            <>
              <button type="button" className="big" onClick={toggleDescription}><Icon name={descriptionOn ? 'sound' : 'muted'} />해설 {descriptionOn ? '끄기' : '켜기'}</button>
              <button type="button" className="big" onClick={replay}><Icon name="back" />해설 다시 듣기</button>
            </>
          ) : canMake(video, 'description') && <MakeButton video={video} name="description" big />}
          <ListenButton label={`다음 영상 ${Math.min(FIVE, nextVideos.length)}개 듣기`} text={() => { remote.pause(); return listOf('다음 영상', nextVideos.slice(0, FIVE)) }} />
          <button type="button" role="switch" aria-checked={support.visualAutoplay} className="wide-button" onClick={() => toggle('visualAutoplay')}>
            <Icon name="next" />다음 영상 자동재생 <span aria-hidden="true">{support.visualAutoplay ? '켜짐' : '꺼짐'}</span>
          </button>
        </div>
        {owner}
        {description}
        {panels}
        <SkipToNext />
        <VisualComments videoId={video.video_id} onListen={() => remote.pause()} />
        <section className="visual-next" aria-label="다음 영상">
          <h2 id="next-videos" tabIndex={-1}>다음 영상</h2>
          <ListStatus />
          <ShowMore videos={nextVideos} step={12}>{(some) => <NumberedList videos={some} more />}</ShowMore>
        </section>
      </div>
    )
  }

  return (
    <div className={theater ? 'watch theater' : 'watch'}>
      <div className="watch-player">{player}</div>
      <div className="watch-info">
        {answer}
        {title}
        {owner}
        {description}
        {captionNote}
        <SkipToNext />
        <Comments videoId={video.video_id} last={video.duration_ms / 1000} onSeek={seekAndPlay} />
      </div>
      <div className="watch-next">
        {panels}
        {list && <QueuePanel list={list} current={video} />}
        <NextVideos current={video} videos={nextVideos} />
      </div>
    </div>
  )
}

// 다음 영상. 위에서 같은 채널이나 같은 주제만 골라 볼 수 있다.
// 댓글은 하나에 Tab이 여러 번 멈추므로, 댓글 앞에서 다음 영상으로 바로 갈 수 있게 한다. Tab으로 닿았을 때만 댓글 제목 줄의 오른쪽 끝에 보인다.
function SkipToNext() {
  return <div className="skip-next"><button type="button" className="button" onClick={() => document.getElementById('next-videos')?.focus()}>다음 영상으로 건너뛰기</button></div>
}

function NextVideos({ current, videos }: { current: Video; videos: Video[] }) {
  const [filter, setFilter] = useState('전체')
  const tests: [name: string, test: (video: Video) => boolean][] = [
    ['전체', () => true],
    [`${current.channel.name} 제공`, (video) => video.channel.name === current.channel.name],
    ['관련 영상', (video) => video.category === current.category],
  ]
  const filters = tests.filter(([, test]) => videos.some(test))
  const swap = useSwap(filter, useSupport().lessMotion) // 버튼은 바로 바뀌고 목록은 옅어졌다가 바뀐다
  const shown = videos.filter((tests.find(([name]) => name === swap.shown) ?? tests[0])[1])
  return (
    <section aria-label="다음 영상">
      <h2 id="next-videos" tabIndex={-1} className="sr-only">다음 영상</h2>
      <ListStatus shape="compact" />
      {filters.length > 1 && (
        <ChipRow label="다음 영상 골라 보기">
          {filters.map(([name]) => <button key={name} type="button" className="chip" aria-pressed={name === filter} onClick={() => setFilter(name)}>{name}</button>)}
        </ChipRow>
      )}
      <ShowMore key={swap.shown} className={swap.className} videos={shown} step={20}>
        {(some) => <ul role="list" className="next-list">{some.map((video) => <li key={video.video_id}><CompactCard video={video} /></li>)}</ul>}
      </ShowMore>
    </section>
  )
}
