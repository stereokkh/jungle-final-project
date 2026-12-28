import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { useSupport } from '../../a11y/support'
import Icon, { type IconName } from '../../shared/Icon'

const CAPTION_SIZES = { 1: 22, 2: 28, 3: 34 }

type FrameProps = {
  label: string
  screen?: ReactNode // 영상
  status: ReactNode // 영상 위에 보이는 글
  overlay?: ReactNode // 영상 위의 카드
  captions: ReactNode
  timeline?: ReactNode
  controls: ReactNode // 왼쪽 버튼
  options: ReactNode // 오른쪽 버튼. 전체 화면 버튼은 여기서 붙인다
}

// 시청과 라이브가 함께 쓰는 플레이어의 모양
export default function PlayerFrame({ label, screen, status, overlay, captions, timeline, controls, options }: FrameProps) {
  const { support } = useSupport()
  const ref = useRef<HTMLElement>(null)
  const [fullscreen, setFullscreen] = useState(false)
  useEffect(() => {
    const update = () => setFullscreen(document.fullscreenElement !== null)
    document.addEventListener('fullscreenchange', update)
    return () => document.removeEventListener('fullscreenchange', update)
  }, [])

  // 자막 크기는 글자·버튼 크기와 따로 고르므로 rem이 아니라 px로 정한다
  const size = (support.visual && support.large ? CAPTION_SIZES[support.captionSize] : 22) + (fullscreen ? 6 : 0)

  return (
    <section
      ref={ref}
      className={support.hearing ? 'player hearing' : 'player'}
      aria-label={label}
      style={{ '--caption-size': `${size}px` } as CSSProperties}
    >
      <div className="screen">{screen}{status}</div>
      {overlay}
      <div className="captions">{captions}</div>
      <div className="player-bar">
        {timeline}
        <div className="controls">
          {controls}
          <div className="controls-right">
            {options}
            {document.fullscreenEnabled && (
              <PlayerButton
                icon="fullscreen"
                label={fullscreen ? '전체 화면 끝내기' : '전체 화면'}
                onClick={() => (fullscreen ? document.exitFullscreen() : ref.current!.requestFullscreen())}
              />
            )}
          </div>
        </div>
      </div>
    </section>
  )
}

type ButtonProps = { label: string; onClick: () => void; icon?: IconName; text?: string; pressed?: boolean; disabled?: boolean }

export function PlayerButton({ label, onClick, icon, text, pressed, disabled }: ButtonProps) {
  return (
    <button type="button" className="player-button" aria-label={label} title={label} aria-pressed={pressed} disabled={disabled} onClick={onClick}>
      {icon ? <Icon name={icon} /> : <span className="letters">{text}</span>}
    </button>
  )
}

// 청각 지원을 켰을 때 플레이어에 나오는 자막 버튼 두 개
export function CaptionToggles({ className }: { className: string }) {
  const { support, toggleHearingOption } = useSupport()
  return (
    <>
      <button type="button" className={className} aria-pressed={support.speechCaptions} onClick={() => toggleHearingOption('speechCaptions', true)}>대사 자막</button>
      <button type="button" className={className} aria-pressed={support.soundCaptions} onClick={() => toggleHearingOption('soundCaptions', true)}>효과음 자막</button>
    </>
  )
}
