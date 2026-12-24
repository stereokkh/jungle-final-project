import { Link, useNavigate } from 'react-router'
import type { CSSProperties } from 'react'
import { useSupport } from '../../a11y/support'
import { useIsMobile } from '../../app/useIsMobile'
import { clock, spokenTime } from '../../data/format'
import { RECOMMENDED, SOUND_MARKS } from '../../data/sample'
import { hasCaptions, hasDescription, type Video } from '../../data/types'
import Icon from '../../shared/Icon'
import PlayerFrame, { CaptionToggles, PlayerButton } from './PlayerFrame'
import { useCues } from './useCues'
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

  // 자막 전체가 켜져 있고 그 종류도 켜져 있을 때만 보여 준다. 배경음악은 효과음 자막에 넣는다.
  const cues = useCues(playback)
  const speech = captionsOn && support.speechCaptions ? cues.filter((cue) => cue.cueType === 'dialogue') : []
  const sounds = captionsOn && support.soundCaptions ? cues.filter((cue) => cue.cueType === 'sfx' || cue.cueType === 'bgm') : []
  const scene = descriptionOn && !answering ? cues.find((cue) => cue.cueType === 'description') : undefined
  const important = support.hearing ? sounds.find((cue) => cue.important) : undefined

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
            value={time}
            onChange={(event) => playback.seek(Number(event.target.value) * 1000)}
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
              onClick={() => playback.seek(mark.at * 1000)}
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
