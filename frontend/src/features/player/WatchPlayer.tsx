import { Link, useNavigate } from 'react-router'
import type { CSSProperties } from 'react'
import { useSupport } from '../../a11y/support'
import { useIsMobile } from '../../app/useIsMobile'
import { clock, spokenTime } from '../../data/format'
import { RECOMMENDED, SCRIPT, SOUND_MARKS, type ScriptLine } from '../../data/sample'
import { hasCaptions, hasDescription, type Video } from '../../data/types'
import Icon from '../../shared/Icon'
import PlayerFrame, { CaptionToggles, PlayerButton } from './PlayerFrame'
import type { Playback } from './usePlayback'

type Props = {
  video: Video
  playback: Playback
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
  const { video, playback, answering, captionsOn, descriptionOn } = props
  const { time, playing } = playback
  const { support } = useSupport()
  const mobile = useIsMobile()
  const navigate = useNavigate()

  // 지금 시각에 보여 줄 줄. seconds는 화면에 남아 있는 시간
  const lineOf = (kind: ScriptLine['kind'], seconds: number) =>
    SCRIPT.findLast((line) => line.kind === kind && line.at <= time && time < line.at + seconds)
  const speech = captionsOn && support.speechCaptions ? lineOf('speech', 5) : undefined
  const sound = captionsOn && support.soundCaptions ? lineOf('sound', 6) : undefined
  const scene = descriptionOn && !answering ? lineOf('description', 6) : undefined

  const duration = Math.round(video.duration_ms / 1000)
  function move(step: number) {
    const index = RECOMMENDED.findIndex((item) => item.video_id === video.video_id)
    const next = RECOMMENDED[(Math.max(index, 0) + step + RECOMMENDED.length) % RECOMMENDED.length]
    navigate(`/watch/${next.video_id}`)
  }

  return (
    <PlayerFrame
      label="영상 플레이어"
      status={answering ? <><Icon name="pause" /> 답하는 동안 멈춤</> : playing ? '영상 화면' : <><Icon name="pause" /> 멈춤</>}
      overlay={
        <>
          {scene && <div className="player-card"><b>음성 해설 중</b>{scene.text}</div>}
          {!scene && support.hearing && sound?.important && <div className="player-card"><b>중요한 소리</b>{sound.text}</div>}
        </>
      }
      captions={
        <>
          {sound && <span className="sound">[{sound.text}]</span>}
          {speech && <span className="speech"><b>[{speech.speaker}]</b> {speech.text}</span>}
        </>
      }
      timeline={
        <div className="timeline">
          <input
            type="range"
            min={0}
            max={duration}
            value={time}
            onChange={(event) => playback.seek(Number(event.target.value))}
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
              onClick={() => playback.seek(mark.at)}
            >
              <span><b>{clock(mark.at)}</b>[{mark.text}]</span>
            </button>
          ))}
        </div>
      }
      controls={
        <>
          <PlayerButton icon={playing ? 'pause' : 'play'} label={playing ? '일시정지' : '재생'} onClick={() => playback.setPlaying(!playing)} />
          <PlayerButton icon="previous" label="이전 영상" onClick={() => move(-1)} />
          <PlayerButton icon="next" label="다음 영상" onClick={() => move(1)} />
          {!mobile && <PlayerButton icon={playback.muted ? 'muted' : 'sound'} label="음소거" pressed={playback.muted} onClick={() => playback.setMuted(!playback.muted)} />}
          <span className="player-time">{clock(time)} / {clock(duration)}</span>
        </>
      }
      options={
        <>
          {support.hearing && hasCaptions(video) && !mobile && (
            <>
              <PlayerButton icon="text" label="대본" pressed={props.scriptOpen} onClick={props.onToggleScript} />
              <CaptionToggles className="player-toggle" />
            </>
          )}
          {(!support.hearing || !hasCaptions(video)) && (
            <PlayerButton text="CC" label="자막 CC" pressed={captionsOn} disabled={!hasCaptions(video)} onClick={props.onToggleCaptions} />
          )}
          <PlayerButton text="AD" label="음성 해설 AD" pressed={descriptionOn} disabled={!hasDescription(video)} onClick={props.onToggleDescription} />
          {!mobile && <Link to="/settings" className="player-button" aria-label="자막·해설 설정" title="자막·해설 설정"><Icon name="settings" /></Link>}
          {!mobile && !support.visual && <PlayerButton icon="wide" label="극장 모드" pressed={props.theater} onClick={props.onToggleTheater} />}
        </>
      }
    />
  )
}
