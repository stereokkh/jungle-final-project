import { useEffect, useId, useMemo, useRef, useState, type CSSProperties, type PointerEvent } from 'react'
import { AFTER_FOCUS, announce } from '../../a11y/announce'
import Retry, { playerOf } from '../../a11y/Retry'
import { tipOf } from '../../a11y/shortcuts'
import { speaking } from '../../a11y/speech'
import { showsSounds, showsSpeech, useSupport } from '../../a11y/support'
import { ApiError, failureText } from '../../data/api'
import { chapterAt, type Chapter } from '../../data/chapters'
import { useApp } from '../../app/AppContext'
import { useIsMobile } from '../../app/useIsMobile'
import { clock, hueOf, spokenTime } from '../../data/format'
import { canMake, isMaking, makeTrack, progressOf, waitOf, type TrackName } from '../../data/making'
import { arrive } from '../../data/notices'
import { SCRIPT } from '../../data/sample'
import { hasCaptions, hasDescription, pathOf, type Video } from '../../data/types'
import { Picture } from '../videos/cards'
import Icon from '../../shared/Icon'
import CaptionBox, { ResetSpot, type Spot } from '../sound/CaptionBox'
import CaptionLine from '../sound/CaptionLine'
import { useShownCues } from '../sound/useShownCues'
import FlyingWord from '../sound/FlyingWord'
import { createStore } from '../../shared/store'
import EndScreen from './EndScreen'
import MusicBars, { inBars } from '../sound/MusicBars'
import NearCaption from '../sound/NearCaption'
import { isSound, languageTags, type Cue } from '../sound/types'
import PlayerFrame, { PlayerButton } from './PlayerFrame'
import ResumeNote from './ResumeNote'
import { stopsAtEnd, useSleep } from './sleep'
import { useCaptionKind } from './captionKind'
import { useCues } from './useCues'
import { nextWaiting, watching } from './mini'
import type { Player } from './types'
import { usePauseAway } from './usePauseAway'
import { usePlayerState } from './usePlayerState'
import VideoScreen from './VideoScreen'

const SCENES = SCRIPT.filter((line) => line.cueType === 'description') // 해설(#80)이 생기면 그것으로 바꾼다
const NONE: Cue[] = []
const COUNTDOWN = 8 // 다음 영상을 재생하기 전에 기다리는 시간(초)
const VISUAL_COUNTDOWN = 20 // 시각 지원은 안내를 다 듣고 취소할 수 있게 더 기다린다(KWCAG 6.2.1 응답시간 조절의 20초)
const showsLeft = createStore(false) // 플레이어의 시간을 남은 시간으로 볼지. 다음 영상에도 이어진다
const NAMES: Record<TrackName, string> = { captions: '자막', description: '해설' }

type Props = {
  video: Video
  player: Player
  element: HTMLVideoElement | null // 예시 영상은 null이다
  nextVideo: Video | undefined
  suggested: Video[] // 자동재생을 꺼 둔 채 끝나면 보여 줄 영상
  inList: boolean // 재생목록의 다음 영상이면 자동재생을 꺼도 이어진다
  onMinimize: () => void
  embed: boolean // 다른 사이트에 붙인 화면. 영화관 모드와 소형 플레이어가 없다
  chapters: Chapter[]
  onOpenChapters: () => void
  onFollow: () => void // 다음 영상으로 넘어가 바로 재생한다
  onMove: { previous: (() => void) | undefined; next: (() => void) | undefined }
  resumed: string | null // 보던 곳부터 이어질 때 알리는 말
  onRestart: () => void
  onCloseResumed: () => void
  answering: boolean
  cues: Cue[]
  hasCues: boolean // 받아 온 자막이 있는지
  noCaptions: boolean // 아직 없거나, 만들어도 낼 것이 없는 영상인지
  polishing: boolean // 먼저 나온 자막이라 서버가 아직 다듬는 중인지. 말하는 사람의 자리는 맨 나중에 온다
  captionsOn: boolean
  onToggleCaptions: () => void
  descriptionOn: boolean
  onToggleDescription: () => void
  theater: boolean
  onToggleTheater: () => void
}

export default function WatchPlayer(props: Props) {
  const { video, player, element, answering, captionsOn, descriptionOn } = props
  const { waiting, failed, paused, currentMs, durationMs } = usePlayerState(player)
  const time = Math.floor(currentMs / 1000)
  const { support, toggle } = useSupport()

  // 대사만, 소리만, 대사와 소리 가운데 고른 것을 보여 준다. 말하는 사람은 대사와 소리를 켰을 때만 적는다
  // 자막 옵션에서 숨긴 소리는 자막, 튀어나오는 글자, 음악 막대에서 모두 뺀다. 대본에는 남는다
  const shown = useShownCues(props.cues)
  const cues = useCues(player, shown)
  const kind = useCaptionKind(player)
  const withSounds = captionsOn && showsSounds(kind)
  const speech = captionsOn && showsSpeech(kind) ? cues.filter((cue) => !isSound(cue)) : []
  const sounds = withSounds ? cues.filter((cue) => isSound(cue) && !(element && inBars(cue, shown))) : [] // 음악은 구석의 막대로 보여 준다
  // 말하는 사람 옆을 골랐으면 그 사람이 보이는 대사는 그 옆에, 누군지 모르는 대사는 빈 가운데에, 나머지는 늘 있던 자리에 둔다. 자막을 직접 옮겼으면 옮긴 자리가 먼저다
  const [spot, setSpot] = useState<Spot | null>(null) // 옮긴 자막의 자리
  useEffect(() => { if (support.captionPlace === 'speaker') setSpot(null) }, [support.captionPlace]) // 옮겨 둔 채로 켜면 아무 일도 안 일어난 것처럼 보인다
  const [low, setLow] = useState<Cue[]>([]) // 옆에도 가운데에도 놓을 자리가 없어 아래로 보낸 줄
  const beside = support.captionPlace === 'speaker' && !spot && element ? speech.filter((cue) => cue.near && !low.includes(cue)) : []
  const scenes = useCues(player, SCENES)
  const scene = descriptionOn && !answering ? scenes[0] : undefined
  const languages = useMemo(() => languageTags(props.cues), [props.cues])
  const lineOf = (cue: Cue) => <CaptionLine key={cue.id} cue={cue} player={player} letterByLetter={support.letterByLetter} withSpeaker={withSounds} language={languages.get(cue.id)} />

  const duration = Math.round((durationMs || video.duration_ms) / 1000)
  const { chapters } = props
  const chapter = chapterAt(chapters, time)
  function toChapter(step: 1 | -1) {
    const to = chapters[chapters.indexOf(chapter!) + step]
    if (!to) return
    player.seekTo(to.at * 1000)
    announce(`챕터 ${to.title}`)
  }

  // 우클릭 메뉴의 [연속 재생](유튜브와 같은 이름). 켜면 끝난 뒤 다음 영상으로 넘어가지 않고 이 영상을 처음부터 다시 재생한다.
  // 이 영상을 보는 동안만 켜 둔다(저장하지 않는다). 취침 타이머를 [영상이 끝날 때]로 정했으면 그것이 먼저다.
  const [loop, setLoop] = useState(false)
  useEffect(() => player.on('ended', () => {
    if (!loop || stopsAtEnd()) return
    player.seekTo(0)
    void player.play()
  }), [player, loop])

  // 영상이 끝나면 다음 영상으로 넘어간다. 그 전에 취소할 수 있다. 시각 지원은 아래의 useVisualNext가 맡는다.
  const [left, setLeft] = useState<number | null>(null)
  const follow = (support.autoplay || props.inList) && !support.visual && props.nextVideo !== undefined && !loop
  useEffect(() => player.on('ended', () => {
    if (!follow || stopsAtEnd()) return
    if (props.inList) return props.onMove.next?.()
    setLeft(COUNTDOWN)
    announce(`${COUNTDOWN}초 뒤에 다음 영상이 재생됩니다. ${props.nextVideo!.title}`)
  }), [player, follow, props.nextVideo, props.inList])
  const visualNext = useVisualNext(player, support.visual && support.visualAutoplay && !loop ? props.nextVideo : undefined, props.onFollow)
  // 넘어갈 영상이 없거나 자동재생을 꺼 두었으면 [다시보기]와 볼 만한 영상을 보여 준다
  const [ended, setEnded] = useState(false)
  useEffect(() => {
    const offs = [
      player.on('ended', () => {
        setEnded(true)
        if (!support.visual && !follow && !loop) announce('영상이 끝났습니다.')
      }),
      player.on('play', () => setEnded(false)),
      player.on('seek', () => setEnded(false)),
    ]
    return () => { for (const off of offs) off() }
  }, [player, support.visual, follow, loop])
  const over = ended && paused && left === null
  const mobile = useIsMobile()
  const remains = showsLeft.use()
  usePauseAway(player, element)
  const { toast } = useApp()
  useSleep(player, () => toast('취침 타이머가 끝나 영상을 멈췄습니다.'))
  useEffect(() => player.on('play', () => setLeft(null)), [player])
  useEffect(() => player.on('seek', () => { if (!atEnd(player)) setLeft(null) }), [player]) // 다시 보려고 앞으로 옮겼다
  useEffect(() => {
    if (left === null) return
    if (left === 0) return props.onMove.next?.()
    const timer = setTimeout(() => setLeft(left - 1), 1000)
    return () => clearTimeout(timer)
  }, [left])

  function statusOf() {
    if (left !== null) return null
    if (answering) return <span><Icon name="pause" /> 답하는 동안 멈춤</span>
    // 멈춘 채로 열고 보던 곳으로 옮겨 둔 영상은 재생을 눌러야 마저 받는 브라우저가 있다. 그때 끝없이 불러오는 것처럼 보이지 않게 한다
    if (waiting && !paused) return <span role="status" className="spinner"><span className="sr-only">불러오는 중</span></span>
    return null
  }

  return (
    <PlayerFrame
      label={support.visual ? '영상 플레이어' : `영상 플레이어, ${video.title}`} // 기본 화면은 영상을 열면 초점이 여기로 오므로 제목을 함께 읽는다(WatchPage). 시각 지원은 위의 제목이 읽힌다
      player={player}
      screen={element ? <VideoScreen element={element} /> : <div className="video-screen sample-screen"><Picture video={video} /></div>}
      video={element}
      status={
        <Retry status={failed ? 'failed' : waiting ? 'loading' : 'ready'} text="영상을 재생할 수 없습니다." loading="영상을 불러오고 있습니다." onRetry={() => void player.play()} goTo={playerOf} className="player-failed">
          {statusOf()}
        </Retry>
      }
      overlay={
        <>
          {props.resumed && <ResumeNote text={props.resumed} player={player} onRestart={props.onRestart} onClose={props.onCloseResumed} />}
          {element && <FlyingWord cues={withSounds ? shown : NONE} player={player} element={element} />}
          {element && <MusicBars cues={withSounds ? shown : NONE} player={player} element={element} busy={{ left: scene !== undefined, right: spot !== null }} />}
          {element && beside.map((cue) => <NearCaption key={cue.id} near={cue.near!} follows={!cue.turn} onFull={() => setLow((old) => [...old.slice(-4), cue])} element={element}>{lineOf(cue)}</NearCaption>)}
          {spot && captionsOn && <ResetSpot onReset={() => setSpot(null)} />}
          {scene && <div className="player-cards"><div className="player-card"><b>해설</b>{scene.text}</div></div>}
          {over && !support.visual && !mobile && props.suggested.length > 0 && <EndScreen videos={props.suggested} />}
          {visualNext}
          {left !== null && (
            <div className="up-next" role="group" aria-label="다음 영상">
              <p>다음 영상 <b>{left}</b>초 후</p>
              <p className="up-next-title">{props.nextVideo!.title}</p>
              <p>{props.nextVideo!.channel.name}</p>
              <div className="row">
                <button type="button" className="player-text" onClick={() => setLeft(null)}>취소</button>
                <button type="button" className="player-text strong" onClick={() => props.onMove.next?.()}>지금 재생</button>
              </div>
            </div>
          )}
        </>
      }
      captions={
        captionsOn && (
          <CaptionBox spot={spot} onMove={setSpot}>
            {[...sounds, ...speech.filter((cue) => !beside.includes(cue))].map(lineOf)}
          </CaptionBox>
        )
      }
      timeline={<Timeline video={video} player={player} time={time} duration={duration} chapters={chapters} />}
      time={`${remains && !support.visual && !mobile ? `-${clock(Math.max(0, duration - time))}` : clock(time)} / ${clock(duration)}`}
      left={remains}
      onTime={() => showsLeft.set(!remains)}
      ended={over && !support.visual}
      chapter={chapter && <button type="button" className="player-text chapter" aria-label={`챕터: ${chapter.title}. 모두 보기`} onClick={props.onOpenChapters}><span>{chapter.title}</span><Icon name="right" /></button>}
      onChapter={chapters.length > 0 ? toChapter : undefined}
      inList={props.inList}
      move={props.embed ? undefined : props.onMove} // 붙여 넣은 화면은 그 영상 하나만 보여 준다
      options={
        <>
          {!support.visual && !props.embed && (
            <button type="button" role="switch" aria-checked={support.autoplay} className="player-button autoplay" aria-label="자동재생" onClick={() => toggle('autoplay')}>
              <span className="mini-switch" aria-hidden="true" /><span className="tip" aria-hidden="true">자동재생 {support.autoplay ? '켜짐' : '꺼짐'}</span>
            </button>
          )}
          {hasCaptions(video)
            ? <PlayerButton text="CC" label={props.noCaptions ? '자막 CC 없음' : '자막 CC'} shortcut={tipOf('captions')} pressed={captionsOn} disabled={!props.hasCues} onClick={props.onToggleCaptions} />
            : <MakeButton video={video} name="captions" />}
          {hasDescription(video)
            ? <PlayerButton text="AD" label="화면 해설 AD, 장면을 말로 설명" shortcut={tipOf('description')} pressed={descriptionOn} onClick={props.onToggleDescription} />
            : <MakeButton video={video} name="description" />}
        </>
      }
      captionsOn={captionsOn}
      onToggleCaptions={props.onToggleCaptions}
      descriptionOn={descriptionOn}
      onToggleDescription={props.onToggleDescription}
      hasCaptions={props.hasCues}
      places={props.cues.some((cue) => cue.near) ? 'found' : props.polishing ? 'finding' : 'none'}
      hasDescription={hasDescription(video)}
      tracks={video.tracks}
      theater={props.theater}
      onToggleTheater={props.embed ? undefined : props.onToggleTheater}
      onMinimize={props.embed ? undefined : props.onMinimize}
      path={pathOf(video)}
      watchLink={props.embed}
      loop={loop}
      onToggleLoop={() => setLoop(!loop)}
    />
  )
}

// 열어 둔 창이나 쓰던 글이 있으면 다음 영상으로 넘어가지 않는다. 넘어가면 사라진다.
const inTheMiddle = () => document.querySelector('dialog[open]') !== null
  || document.activeElement?.matches('input:not([type=range], [type=checkbox], [type=radio])') === true
  || [...document.querySelectorAll<HTMLInputElement>('main .write input')].some((box) => box.value.trim() !== '')

// 재생 위치를 맨 끝으로 옮긴 것은 다시 보려는 것이 아니다
const atEnd = (player: Player) => player.getCurrentMs() >= player.getState().durationMs - 500

// 시각 지원의 다음 영상 자동재생(#363). 켠 사람에게만 한다. 영상이 끝나면 알리고, 20초 뒤에 넘어간다.
// 안내는 한 번만 들리게 한 길로만 보낸다. 플레이어 둘레에 초점이 있으면 [취소]로 옮겨 그 설명으로 읽히게 하고,
// 댓글처럼 다른 곳에 있으면 초점은 그대로 두고 알림으로 보낸다. 어디에 있든 Esc로 취소한다.
// 전체 화면의 첫 Esc는 브라우저가 전체 화면을 끝내는 데 쓰고 알려 주지 않으므로, 전체 화면이 끝난 것도 취소로 본다. 재생 위치를 앞으로 옮겨도 취소한다.
function useVisualNext(player: Player, next: Video | undefined, onFollow: () => void) {
  const [left, setLeft] = useState<number | null>(null)
  const [ended, setEnded] = useState(false)
  const talking = speaking.use() !== null // 마지막 해설을 아직 읽고 있으면 다 읽은 뒤에 알린다
  const cancelRef = useRef<HTMLButtonElement>(null)
  const from = useRef<HTMLElement | null>(null) // 취소하면 돌아갈 곳
  const about = useId()
  const waiting = left !== null
  const text = `영상이 끝났습니다. ${VISUAL_COUNTDOWN}초 뒤에 다음 영상을 재생합니다. ${next?.title}. 취소하려면 Esc를 누르세요.`

  function stop(said: string) {
    setLeft(null)
    setTimeout(() => announce(said), AFTER_FOCUS)
  }
  useEffect(() => player.on('ended', () => { if (next && !stopsAtEnd()) setEnded(true) }), [player, next])
  useEffect(() => player.on('play', () => { setEnded(false); setLeft(null) }), [player])
  useEffect(() => player.on('seek', () => { if (!atEnd(player)) setEnded(false) }), [player])
  useEffect(() => { if (!next) { setEnded(false); setLeft(null) } }, [next])
  useEffect(() => {
    if (!ended || talking) return
    setEnded(false)
    if (inTheMiddle()) return announce(BUSY)
    setLeft(VISUAL_COUNTDOWN)
  }, [ended, talking])
  useEffect(() => {
    nextWaiting.set(waiting)
    if (!waiting) return
    const active = document.activeElement as HTMLElement | null
    if (active === null || active === document.body || active.closest('.player, .video-title, .big-buttons')) {
      from.current = active === document.body ? null : active
      cancelRef.current?.focus()
    } else announce(text)
    const onKeyDown = (event: KeyboardEvent) => {
      // 열린 창과 설정은 Esc로 먼저 닫힌다
      if (event.key === 'Escape' && !document.querySelector('dialog[open], .player-settings')) cancel()
    }
    const onFullscreen = () => { if (!document.fullscreenElement) cancel() }
    document.addEventListener('keydown', onKeyDown, true)
    document.addEventListener('fullscreenchange', onFullscreen)
    const offSeek = player.on('seek', () => { if (!atEnd(player)) cancel() })
    function off() {
      document.removeEventListener('keydown', onKeyDown, true)
      document.removeEventListener('fullscreenchange', onFullscreen)
      offSeek()
    }
    function cancel() {
      off() // 한 번만 알린다
      stop(CANCELLED)
    }
    return () => {
      off()
      nextWaiting.set(false)
      // 누른 버튼이 사라졌으면 전에 있던 곳으로 돌아간다
      setTimeout(() => { if (document.activeElement === document.body) (from.current ?? document.querySelector<HTMLElement>('h1'))?.focus() })
    }
  }, [waiting])
  useEffect(() => {
    if (left === null) return
    if (left === 0) return inTheMiddle() ? stop(BUSY) : onFollow()
    const timer = setTimeout(() => setLeft(left - 1), 1000)
    return () => clearTimeout(timer)
  }, [left])

  if (left === null || !next) return null
  return (
    <div className="up-next" role="group" aria-label="다음 영상">
      <p>다음 영상 <b>{left}</b>초 후</p>
      <p className="up-next-title">{next.title}</p>
      <p>{next.channel.name}</p>
      <p id={about} hidden>{text}</p>
      <div className="row">
        <button ref={cancelRef} type="button" className="player-text" aria-describedby={about} onClick={() => stop(CANCELLED)}>취소</button>
        <button type="button" className="player-text strong" onClick={onFollow}>지금 재생</button>
      </div>
    </div>
  )
}
const CANCELLED = '다음 영상으로 넘어가지 않습니다.'
const BUSY = '영상이 끝났습니다. 열어 둔 창이나 쓰던 글이 있어 다음 영상으로 넘어가지 않습니다.'

// 자막이나 해설이 없는 영상에서 그 버튼 자리에 나온다. 한 번 만들면 다음 사람은 바로 쓴다.
export function MakeButton({ video, name, big = false }: { video: Video; name: TrackName; big?: boolean }) {
  const { toast } = useApp()
  const { change, setCaptions, support } = useSupport()
  const mobile = useIsMobile()
  const status = video.tracks[name]
  const label = NAMES[name]
  const making = isMaking(status)
  const wait = making && name === 'captions' ? waitOf(video.video_id).short : ''

  // 해설 만들기는 서버에 연결되기 전(#76)이라, 만드는 중일 때만 알린다. 휴대폰에서는 자리가 좁아 설정 창에서만 알린다
  const able = canMake(video, name) || (name === 'captions' && making)
  if (!able && (!making || mobile)) return null

  async function make() {
    const waiting = () => name === 'captions' ? waitOf(video.video_id).long : '' // 누른 뒤에 받은 순번이라 그때 다시 읽는다
    if (making) return toast(able ? `${label}을 만들고 있습니다.${waiting()} 다 되면 알려 드립니다.` : progressOf(name, status)!.text)
    const start = () => toast(`AI가 ${label}을 만들기 시작했습니다.${waiting()} 다 되면 알려 드립니다.`)
    let finished = false
    const done = (ok: boolean) => {
      finished = true
      if (!ok) return toast(`${video.title} 영상의 ${label}을 만들지 못했습니다.`)
      if (name === 'captions') setCaptions(support.captionKind)
      else change({ description: true })
      // 아직 그 영상을 보고 있으면 바로 알리고, 떠났으면 알림 목록에 넣는다
      if (watching.get()?.video_id === video.video_id) toast(`${label}을 다 만들었습니다. 이제 바로 ${name === 'captions' ? '볼' : '들을'} 수 있습니다.`)
      else arrive({ id: `${video.video_id}:${name}`, option: 'making', channel: video.channel.name, text: `요청한 ${label}이 준비됐습니다: ${video.title}`, when: '방금', important: true, video })
    }
    try {
      await makeTrack(video, name, done)
      if (!finished) start()
    } catch (error) {
      const code = error instanceof ApiError ? error.status : 0
      toast(code === 429 ? `지금은 요청이 많아 ${label}을 만들 수 없습니다. 잠시 뒤에 다시 시도해 주세요.`
        : code === 409 ? `이 영상은 ${label}을 만들 수 없습니다.` : failureText(error))
    }
  }
  return (
    <button type="button" className={big ? 'big' : 'player-text make'} onClick={make}>
      {big && !making && <Icon name="sound" />}
      {making ? <><span className="making" aria-hidden="true" />{label} {able ? '만드는 중' : progressOf(name, status)!.short}{wait && <span className="wait">{wait}</span>}</> : `${label} ${status === 'failed' ? '다시 만들기' : '만들기'}`}
    </button>
  )
}

function Timeline({ video, player, time, duration, chapters }: { video: Video; chapters: Chapter[]; player: Player; time: number; duration: number }) {
  const [spoken, setSpoken] = useState(time) // 초점이 있는 동안 1초마다 다시 읽지 않게, 사람이 옮겼을 때만 바꾼다
  // 키보드나 화면 낭독기로 초점을 둔 동안에는 값(value)도 멈춘다. 읽는 글(aria-valuetext)이 같아도 값이 1초마다 바뀌면
  // 내레이터와 NVDA가 같은 시각을 계속 다시 읽는다. 재생한 만큼 차오르는 막대(--played)는 그대로 움직인다.
  const [held, setHeld] = useState(false)
  const [hover, setHover] = useState<number | null>(null)
  const last = useRef(0) // 마우스가 떠난 뒤 옅어지는 동안 보일 자리
  if (hover !== null) last.current = hover
  const go = (seconds: number) => {
    player.seekTo(seconds * 1000)
    setSpoken(seconds)
  }
  useEffect(() => player.on('seek', ({ currentMs }) => setSpoken(Math.floor(currentMs / 1000))), [player])
  function point(event: PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    setHover(Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)))
  }
  return (
    <div className="timeline" onPointerMove={point} onPointerLeave={() => setHover(null)}>
      <input
        type="range"
        min={0}
        max={duration}
        value={held ? Math.min(spoken, duration) : Math.min(time, duration)}
        className={held ? 'held' : undefined}
        onFocus={(event) => { setSpoken(time); setHeld(event.currentTarget.matches(':focus-visible')) }} // 마우스로 누른 것은 빼서, 끌 때 손잡이가 멈추지 않게 한다
        onBlur={() => setHeld(false)}
        onChange={(event) => go(Number(event.target.value))}
        style={{ '--played': `${(time / duration) * 100}%` } as CSSProperties}
        aria-label="재생 위치"
        aria-valuetext={spokenTime(spoken)}
      />
      {(hover !== null || last.current > 0) && (
        // 유튜브는 그 시각의 장면을 보여 준다. 장면 그림을 서버가 만들어 주기 전까지는 영상의 대표 그림을 쓴다.
        <span className={hover === null ? 'timeline-tip gone' : 'timeline-tip'} aria-hidden="true" style={{ '--at': `${last.current * 100}%`, '--hue': hueOf(video.title) } as CSSProperties}>
          <span className="timeline-scene"><Picture video={video} /></span>
          {chapters.length > 0 && <b>{chapterAt(chapters, last.current * duration)?.title}</b>}
          <span className="timeline-time">{clock(Math.round(last.current * duration))}</span>
        </span>
      )}
      {chapters.slice(1).map(({ at }) => <span key={at} className="chapter-gap" aria-hidden="true" style={{ left: `${(at / duration) * 100}%` }} />)}
    </div>
  )
}
