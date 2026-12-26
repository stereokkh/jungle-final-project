import { Link } from 'react-router'
import type { CSSProperties } from 'react'
import { useSupport } from '../../a11y/support'
import { useIsMobile } from '../../app/useIsMobile'
import { clock, spokenTime } from '../../data/format'
import { SOUND_MARKS } from '../../data/sample'
import { hasCaptions, hasDescription, type Video } from '../../data/types'
import Icon from '../../shared/Icon'
import PlayerFrame, { CaptionToggles, PlayerButton } from './PlayerFrame'
import { useCues } from './useCues'
import type { Player } from './types'
import { usePlayerState } from './usePlayerState'
import VideoScreen from './VideoScreen'

type Props = {
  video: Video
  player: Player
  element: HTMLVideoElement | null // 예시 영상은 null이다
  onMove: { previous: (() => void) | undefined; next: (() => void) | undefined }
  answering: boolean
  captionsOn: boolean
  onToggleCaptions: () => void
  descriptionOn: boolean
  onToggleDescription: () => void
  scriptOpen: boolean
  onToggleScript: () => void
  theater: boolean
  onToggleTheater: () => void
}

export default function WatchPlayer(props: Props) {
  const { video, player, element, answering, captionsOn, descriptionOn } = props
  const { paused, waiting, failed, muted, currentMs, durationMs } = usePlayerState(player)
  const time = Math.floor(currentMs / 1000)
  const { support } = useSupport()
  const mobile = useIsMobile()

  // 자막 전체가 켜져 있고 그 종류도 켜져 있을 때만 보여 준다. 배경음악은 효과음 자막에 넣는다.
  const cues = useCues(player)
  const speech = captionsOn && support.speechCaptions ? cues.filter((cue) => cue.cueType === 'dialogue') : []
  const sounds = captionsOn && support.soundCaptions ? cues.filter((cue) => cue.cueType === 'sfx' || cue.cueType === 'bgm') : []
  const scene = descriptionOn && !answering ? cues.find((cue) => cue.cueType === 'description') : undefined
  const important = support.hearing ? sounds.find((cue) => cue.important) : undefined

  const duration = Math.round((durationMs || video.duration_ms) / 1000)

  function statusOf() {
    if (failed) {
      return (
        <div role="alert" className="player-failed">
          <p>영상을 재생할 수 없습니다.</p>
          <button type="button" className="button" onClick={() => void player.play()}>다시 시도</button>
        </div>
      )
    }
    if (answering) return <span><Icon name="pause" /> 답하는 동안 멈춤</span>
    if (paused) return <span><Icon name="pause" /> 멈춤</span>
    if (waiting) return <span role="status">불러오는 중</span>
    return element ? null : '영상 화면'
  }

  return (
    <PlayerFrame
      label="영상 플레이어"
      screen={element && <VideoScreen element={element} player={player} />}
      status={statusOf()}
      overlay={
        // 해설과 중요한 소리는 서로 가리지 않게 위아래로 놓는다
        <div className="player-cards">
          {scene && <div className="player-card"><b>음성 해설 중</b>{scene.text}</div>}
          {important && <div className="player-card"><b>중요한 소리</b>{important.text}</div>}
        </div>
      }
      captions={
        <>
          {sounds.map((cue) => <span key={cue.startMs} className="sound">[{cue.text}]</span>)}
          {speech.map((cue) => <span key={cue.startMs} className="speech"><b>[{cue.speaker}]</b> {cue.text}</span>)}
        </>
      }
      timeline={
        <div className="timeline">
          <input
            type="range"
            min={0}
            max={duration}
            value={Math.min(time, duration)}
            onChange={(event) => player.seekTo(Number(event.target.value) * 1000)}
            style={{ '--played': `${(time / duration) * 100}%` } as CSSProperties}
            aria-label="재생 위치"
            aria-valuetext={spokenTime(time)}
          />
          {/* 마우스로 고르는 소리 표시. 키보드와 스크린 리더는 같은 내용을 대본에서 고른다 */}
          {captionsOn && support.hearing && SOUND_MARKS.filter((mark) => mark.at < duration).map((mark) => (
            <button
              key={mark.at}
              type="button"
              tabIndex={-1}
              aria-hidden="true"
              className={mark.important ? 'mark important' : 'mark'}
              style={{ left: `${(mark.at / duration) * 100}%` }}
              onClick={() => player.seekTo(mark.at * 1000)}
            >
              <span><b>{clock(mark.at)}</b>[{mark.text}]</span>
            </button>
          ))}
        </div>
      }
      controls={
        <>
          <PlayerButton icon={paused ? 'play' : 'pause'} label={paused ? '재생' : '일시정지'} onClick={player.toggle} />
          <PlayerButton icon="previous" label="이전 영상" disabled={!props.onMove.previous} onClick={() => props.onMove.previous?.()} />
          <PlayerButton icon="next" label="다음 영상" disabled={!props.onMove.next} onClick={() => props.onMove.next?.()} />
          {!mobile && <PlayerButton icon={muted ? 'muted' : 'sound'} label="음소거" pressed={muted} onClick={() => player.setMuted(!muted)} />}
          <span className="player-time">{clock(time)} / {clock(duration)}</span>
        </>
      }
      options={
        <>
          {support.hearing && hasCaptions(video) && !mobile && (
            <>
              <PlayerButton icon="text" label="대본" pressed={props.scriptOpen} onClick={props.onToggleScript} />
              {captionsOn && <CaptionToggles className="player-toggle" />}
            </>
          )}
          <PlayerButton text="CC" label="자막 CC" pressed={captionsOn} disabled={!hasCaptions(video)} onClick={props.onToggleCaptions} />
          <PlayerButton text="AD" label="음성 해설 AD" pressed={descriptionOn} disabled={!hasDescription(video)} onClick={props.onToggleDescription} />
          {!mobile && <Link to="/settings" className="player-button" aria-label="자막·해설 설정" title="자막·해설 설정"><Icon name="settings" /></Link>}
          {!mobile && !support.visual && <PlayerButton icon="wide" label="극장 모드" pressed={props.theater} onClick={props.onToggleTheater} />}
        </>
      }
    />
  )
}
