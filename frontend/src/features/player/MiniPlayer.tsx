import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { announce } from '../../a11y/announce'
import { keyOf, shortcuts, type ShortcutId } from '../../a11y/shortcuts'
import { useApp } from '../../app/AppContext'
import { showsSounds, showsSpeech } from '../../a11y/support'
import { clock, spokenTime } from '../../data/format'
import { pathOf, type Video } from '../../data/types'
import Icon, { type IconName } from '../../shared/Icon'
import { leaveBehind } from '../../shared/motion'
import { isSound } from '../sound/types'
import { useCaptions } from '../sound/useCaptions'
import { useShownCues } from '../sound/useShownCues'
import { Picture } from '../videos/cards'
import { aroundInQueue, closeMini, mini, playInMini, queue, type Held } from './mini'
import { useSleep } from './sleep'
import { useCaptionKind } from './captionKind'
import { useCues } from './useCues'
import { useKeepPosition } from './useKeepPosition'
import { usePauseAway } from './usePauseAway'
import { usePlayerState } from './usePlayerState'
import VideoScreen from './VideoScreen'

// 다른 화면을 보는 동안 오른쪽 아래에서 이어서 재생한다
export default function MiniPlayer() {
  const held = mini.use()
  return held && <Player key={held.video.video_id} {...held} />
}

function Player({ video, player, element }: Held) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { toast } = useApp()
  const { paused, currentMs, durationMs, captionsOn } = usePlayerState(player)
  const kind = useCaptionKind(player)
  const cues = useCues(player, useShownCues(useCaptions(video).cues)).filter((cue) => captionsOn && (isSound(cue) ? showsSounds : showsSpeech)(kind))
  const list = queue.use()
  const { at, next, previous } = list ? aroundInQueue(list, video) : { at: -1, next: undefined, previous: undefined }
  const ref = useRef<HTMLElement>(null)
  useKeepPosition(video, player)
  usePauseAway(player, element)
  // 초점이 있는 동안 1초마다 다시 읽지 않게, 사람이 옮겼을 때와 초점을 받았을 때만 읽을 시각을 바꾼다(WatchPlayer의 Timeline과 같다)
  const [spoken, setSpoken] = useState(() => Math.floor(player.getCurrentMs() / 1000))
  const [held, setHeld] = useState(false) // 키보드로 초점을 둔 동안에는 값도 멈춘다(WatchPlayer의 Timeline과 같다)
  useEffect(() => player.on('seek', ({ currentMs: ms }) => setSpoken(Math.floor(ms / 1000))), [player])
  useSleep(player, () => toast('취침 타이머가 끝나 영상을 멈췄습니다.'))

  useEffect(() => player.on('ended', () => { if (next) setTimeout(() => playInMini(next)) }), [player, next])
  // 시청 화면에서 줄이면 누른 버튼이 사라지므로 이곳으로 초점을 옮긴다. 화면 제목으로 가는 초점보다 늦게 옮긴다.
  useEffect(() => { announce(`소형 플레이어: ${video.title}`) }, [video])

  const move = (to: Video) => playInMini(to)
  function close() {
    leaveBehind(ref.current!, 366)
    closeMini()
    queue.set(null)
    document.querySelector('h1')?.focus()
  }
  function onKeyDown(event: KeyboardEvent) {
    if (event.metaKey) return
    const onRange = (event.target as HTMLElement).matches('input')
    const chosen: Partial<Record<ShortcutId, () => void>> = {
      mini: () => { navigate(pathOf(video)) },
      play: player.toggle,
      mute: () => player.setMuted(!player.getState().muted),
      back: () => player.seekBy(-10_000),
      forward: () => player.seekBy(10_000),
    }
    const fixed: Record<string, (() => void) | false> = {
      Escape: close,
      ArrowLeft: !onRange && (() => player.seekBy(-5000)),
      ArrowRight: !onRange && (() => player.seekBy(5000)),
    }
    const id = shortcuts.userOf(keyOf(event))
    const run = id ? chosen[id] : !event.ctrlKey && !event.altKey && fixed[event.key]
    if (!run) return
    event.preventDefault()
    run()
  }
  const button = (icon: IconName, label: string, onClick: (() => void) | undefined, className = '') => (
    <button type="button" className={`mini-button ${className}`} aria-label={label} title={label} disabled={!onClick} onClick={onClick}><Icon name={icon} /></button>
  )
  const seconds = Math.floor(currentMs / 1000)
  const total = Math.round((durationMs || video.duration_ms) / 1000)
  const over = paused && seconds >= total

  return (
    <section ref={ref} className="mini-player" aria-label="소형 플레이어" data-at={pathname} onKeyDown={onKeyDown}>
      <div className="mini-screen">
        {element ? <VideoScreen element={element} /> : <div className="video-screen sample-screen"><Picture video={video} /></div>}
        <div className="captions" aria-hidden="true">{cues.map((cue) => <span key={cue.id}>{cue.song ? `♪ ${cue.text} ♪` : cue.text}</span>)}</div>
        <div className="mini-controls">
          {button('expand', '펼치기', () => { navigate(pathOf(video)) }, 'mini-expand')}
          {button('close', '소형 플레이어 닫기', close, 'mini-close')}
          <div className="mini-middle">
            {list && button('previous', '이전 영상', previous && (() => move(previous)), 'solid')}
            {button(!paused ? 'pause' : over ? 'replay' : 'play', !paused ? '일시정지' : over ? '다시보기' : '재생', player.toggle, over ? 'mini-play' : 'solid mini-play')}
            {list && button('next', '다음 영상', next && (() => move(next)), 'solid')}
          </div>
          <span className="mini-time" aria-hidden="true">{clock(Math.min(seconds, total))} / {clock(total)}</span>
        </div>
        <input
          type="range"
          min={0}
          max={total}
          value={held ? Math.min(spoken, total) : Math.min(seconds, total)}
          className={held ? 'held' : undefined}
          onFocus={(event) => { setSpoken(seconds); setHeld(event.currentTarget.matches(':focus-visible')) }}
          onBlur={() => setHeld(false)}
          onChange={(event) => { player.seekTo(Number(event.target.value) * 1000); setSpoken(Number(event.target.value)) }}
          style={{ '--played': `${(seconds / total) * 100}%` } as CSSProperties}
          aria-label="재생 위치"
          aria-valuetext={spokenTime(spoken)}
        />
      </div>
      <button type="button" className="mini-title" onClick={() => { navigate(pathOf(video)) }}>
        <b>{video.title}</b>
        <small>{video.channel.name}{list && at >= 0 && ` · ${list.name} ${at + 1}/${list.videos.length}`}</small>
        <span className="sr-only">, 시청 화면으로 돌아가기</span>
      </button>
    </section>
  )
}
