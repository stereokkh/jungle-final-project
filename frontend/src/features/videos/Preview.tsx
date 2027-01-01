import { useEffect, useState, type CSSProperties, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import { showsSounds, showsSpeech, useSupport } from '../../a11y/support'
import { clock } from '../../data/format'
import { hasCaptions, type Video } from '../../data/types'
import Icon from '../../shared/Icon'
import { createStore } from '../../shared/store'
import { useCues } from '../player/useCues'
import { createFor } from '../player/usePlayer'
import { usePlayerState } from '../player/usePlayerState'
import VideoScreen from '../player/VideoScreen'
import { isSound } from '../sound/types'
import { useCaptions } from '../sound/useCaptions'
import { useShownCues } from '../sound/useShownCues'

const WAIT = 300 // 유튜브에서 잰 값. 지나가는 마우스에는 영상을 받지 않는다(ms)
// 소리와 자막을 바꾸면 다음 미리보기에도 이어진다. 새로 고치면 처음으로 돌아간다. 소리가 꺼진 채로 나오므로 자막은 켜 둔다.
const choice = createStore({ muted: true, captions: true })

// 카드에 마우스를 올리고 있으면 그림 자리에서 소리 없이 재생한다(유튜브의 미리보기).
// 터치와 키보드 초점으로는 재생하지 않고, 시각 지원, 움직임 줄이기, 데이터 절약에서도 재생하지 않는다. 설정에서 끌 수 있고 Esc로도 멈춘다.
// 미리보기의 버튼은 마우스로만 쓰는 것이라 Tab 순서와 화면 낭독기에서 뺀다. 같은 일을 시청 화면에서 모두 할 수 있다.
export function usePreview(video: Video): { preview: ReactNode; hover: { onPointerEnter: (event: PointerEvent) => void; onPointerLeave: () => void } } {
  const { support, lessMotion } = useSupport()
  const [over, setOver] = useState(false)
  const [on, setOn] = useState(false)
  const { connection } = navigator as Navigator & { connection?: { saveData?: boolean } }
  const allowed = support.previews && !support.visual && !lessMotion && !video.live && !connection?.saveData
  useEffect(() => {
    if (!over || !allowed) return
    const stop = () => setOver(false)
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === 'Escape') stop() }
    const timer = setTimeout(() => setOn(true), WAIT)
    document.addEventListener('keydown', onKeyDown)
    document.addEventListener('visibilitychange', stop)
    return () => {
      clearTimeout(timer)
      setOn(false)
      document.removeEventListener('keydown', onKeyDown)
      document.removeEventListener('visibilitychange', stop)
    }
  }, [over, allowed])
  return {
    preview: on && <Preview video={video} />,
    hover: { onPointerEnter: (event) => { if (event.pointerType === 'mouse') setOver(true) }, onPointerLeave: () => setOver(false) },
  }
}

function Preview({ video }: { video: Video }) {
  const [{ player, element }] = useState(() => createFor(video, true))
  const { support: { captionKind } } = useSupport()
  const { muted, captions } = choice.use()
  const { currentMs, durationMs, failed } = usePlayerState(player)
  const [started, setStarted] = useState(false) // 첫 장면이 나올 때까지는 그림을 그대로 둔다
  const cues = useCues(player, useShownCues(useCaptions(video).cues)).filter((cue) => (isSound(cue) ? showsSounds : showsSpeech)(captionKind))
  useEffect(() => { player.setMuted(muted) }, [player, muted])
  useEffect(() => {
    const off = player.on('timeupdate', () => setStarted(true))
    void player.play()
    return () => { off(); player.destroy() }
  }, [player])
  if (failed) return null

  const total = durationMs || video.duration_ms
  const button = (name: string, icon: ReactNode, onClick: () => void, disabled = false) => (
    <button type="button" tabIndex={-1} title={name} disabled={disabled} onMouseDown={(event: MouseEvent) => event.preventDefault()} onClick={onClick}>{icon}</button>
  )
  const able = hasCaptions(video)
  return (
    <span className={started ? 'preview started' : 'preview'} aria-hidden="true">
      {element && <span><VideoScreen element={element} /></span>}
      {captions && started && cues.length > 0 && <span className="preview-captions">{cues.map((cue) => <span key={cue.id}>{cue.song ? `♪ ${cue.text} ♪` : cue.text}</span>)}</span>}
      <span className="preview-buttons">
        {button(muted ? '소리 켜기' : '음소거', <Icon name={muted ? 'muted' : 'sound'} />, () => choice.set({ ...choice.get(), muted: !muted }))}
        {button(!able ? '자막이 아직 준비되지 않았습니다' : captions ? '자막 끄기' : '자막 켜기', <span className={able && captions ? 'letters on' : 'letters'}>CC</span>, () => choice.set({ ...choice.get(), captions: !captions }), !able)}
      </span>
      <span className="length">{clock(Math.max(0, Math.round((total - currentMs) / 1000)))}</span>
      <span className="preview-bar" style={{ '--played': `${(currentMs / total) * 100}%` } as CSSProperties} />
    </span>
  )
}
