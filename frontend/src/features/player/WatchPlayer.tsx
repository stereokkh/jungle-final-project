import { Link } from 'react-router'
import { useMemo, useState, type CSSProperties, type MouseEvent } from 'react'
import { announce } from '../../a11y/announce'
import { showsCaption, useSupport } from '../../a11y/support'
import { useIsMobile } from '../../app/useIsMobile'
import { clock, spokenTime } from '../../data/format'
import { SCRIPT } from '../../data/sample'
import { hasDescription, type Video } from '../../data/types'
import Icon from '../../shared/Icon'
import CaptionBox, { type Spot } from '../sound/CaptionBox'
import CaptionLine from '../sound/CaptionLine'
import FlyingWord from '../sound/FlyingWord'
import { isSound, languageTags, type Cue } from '../sound/types'
import PlayerFrame, { CaptionToggles, PlayerButton } from './PlayerFrame'
import { useCues } from './useCues'
import type { Player } from './types'
import { usePlayerState } from './usePlayerState'
import VideoScreen from './VideoScreen'

const SCENES = SCRIPT.filter((line) => line.cueType === 'description') // 해설(#80)이 생기면 그것으로 바꾼다
const NONE: Cue[] = []

type Props = {
  video: Video
  player: Player
  element: HTMLVideoElement | null // 예시 영상은 null이다
  onMove: { previous: (() => void) | undefined; next: (() => void) | undefined }
  answering: boolean
  cues: Cue[]
  hasCues: boolean // 받아 온 자막이 있는지
  noCaptions: boolean // 아직 없거나, 만들어도 낼 것이 없는 영상인지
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

  // 자막 전체가 켜져 있고 그 종류도 켜져 있을 때만 보여 준다
  const languages = useMemo(() => languageTags(props.cues), [props.cues])
  const cues = useCues(player, props.cues)
  const scenes = useCues(player, SCENES)
  const [spot, setSpot] = useState<Spot | null>(null) // 옮긴 자막의 자리
  function resetSpot(event: MouseEvent) {
    // 누른 버튼이 사라지므로 초점을 자막으로 옮긴다
    event.currentTarget.closest('.player')!.querySelector<HTMLElement>('.caption-box')!.focus()
    setSpot(null)
    announce('자막을 원래 자리로 옮겼습니다.')
  }
  const speech = captionsOn && showsCaption(support, 'speechCaptions') ? cues.filter((cue) => !isSound(cue)) : []
  const soundsOn = captionsOn && showsCaption(support, 'soundCaptions')
  const sounds = soundsOn ? cues.filter(isSound) : []
  const scene = descriptionOn && !answering ? scenes[0] : undefined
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
        <>
        {element && <FlyingWord cues={soundsOn ? props.cues : NONE} player={player} element={element} />}
        <div className="player-cards">
          {scene && <div className="player-card"><b>음성 해설 중</b>{scene.text}</div>}
          {important && <div className="player-card"><b>중요한 소리</b>{important.text}</div>}
        </div>
        </>
      }
      captions={
        captionsOn && (
          <CaptionBox spot={spot} onMove={setSpot}>
            {[...sounds, ...speech].map((cue) => (
              <CaptionLine key={cue.id} cue={cue} player={player} letterByLetter={support.letterByLetter} language={languages.get(cue.id)} />
            ))}
          </CaptionBox>
        )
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
          {/* 나타나도 옆 버튼이 밀리지 않게 맨 왼쪽에 둔다 */}
          {spot && captionsOn && <button type="button" className="player-toggle" onClick={resetSpot}>자막 자리 되돌리기</button>}
          {support.hearing && props.hasCues && !mobile && (
            <>
              <PlayerButton icon="text" label="대본" pressed={props.scriptOpen} onClick={props.onToggleScript} />
              {captionsOn && <CaptionToggles className="player-toggle" cues={props.cues} />}
            </>
          )}
          <PlayerButton text="CC" label={props.noCaptions ? '자막 CC 없음' : '자막 CC'} pressed={captionsOn} disabled={!props.hasCues} onClick={props.onToggleCaptions} />
          <PlayerButton text="AD" label="음성 해설 AD" pressed={descriptionOn} disabled={!hasDescription(video)} onClick={props.onToggleDescription} />
          {!mobile && <Link to="/settings" className="player-button" aria-label="자막·해설 설정" title="자막·해설 설정"><Icon name="settings" /></Link>}
          {!mobile && !support.visual && <PlayerButton icon="wide" label="극장 모드" pressed={props.theater} onClick={props.onToggleTheater} />}
        </>
      }
    />
  )
}
