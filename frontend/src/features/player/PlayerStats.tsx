import { useEffect, useRef, useState, type CSSProperties } from 'react'
import Icon from '../../shared/Icon'
import type { Player } from './types'

type Source = { player: Player; element: HTMLVideoElement | null; path?: string }
const NONE = '잴 수 없음' // 예시 영상이거나, 브라우저가 알려 주지 않는 값

// 지금 받아 둔 영상이 몇 초치 남았는지
function bufferedOf(element: HTMLVideoElement | null) {
  if (!element) return null
  const { buffered, currentTime } = element
  for (let index = 0; index < buffered.length; index += 1) {
    if (buffered.start(index) <= currentTime + 0.1 && buffered.end(index) >= currentTime) return buffered.end(index) - currentTime
  }
  return 0
}

// 재생이 매끄럽지 않을 때 까닭을 찾는 데 쓰는 값들. 브라우저가 실제로 알려 주는 것만 적는다.
function factsOf({ player, element, path }: Source): [name: string, value: string][] {
  const state = player.getState()
  const quality = element?.getVideoPlaybackQuality?.()
  const box = document.querySelector('.player .screen')?.getBoundingClientRect()
  const buffered = bufferedOf(element)
  const speed = (navigator as Navigator & { connection?: { downlink?: number } }).connection?.downlink // 파이어폭스와 사파리에는 없다
  return [
    ['영상 번호', path?.split('/').at(-1) ?? NONE],
    ['화면 크기 / 장면', `${box ? `${Math.round(box.width)}×${Math.round(box.height)}` : NONE} / ${quality ? `${quality.totalVideoFrames}장 중 ${quality.droppedVideoFrames}장 놓침` : NONE}`],
    ['지금 화질 / 고른 화질', `${element?.videoWidth ? `${element.videoWidth}×${element.videoHeight}` : NONE} / ${state.quality === null ? '자동' : `${state.quality}p`}`],
    ['음량 / 재생 속도', `${Math.round(state.volume * 100)}%${state.muted ? ' (음소거)' : ''} / ${state.rate}배`],
    ['인터넷 속도(어림)', speed === undefined ? NONE : `${speed}Mbps`],
    ['받아 둔 영상', buffered === null ? NONE : `${buffered.toFixed(1)}초`],
    ['재생 위치', `${(state.currentMs / 1000).toFixed(1)}초${state.durationMs ? ` / ${(state.durationMs / 1000).toFixed(1)}초` : ''}`],
    ['시각', new Date().toLocaleString('ko-KR')],
  ]
}

// [디버그 정보 복사]에 쓰는 글. 이름이나 아이디처럼 누구인지 알 수 있는 것은 넣지 않는다
export const debugText = (source: Source) => [...factsOf(source), ['브라우저', navigator.userAgent], ['주소', window.location.href]].map(([name, value]) => `${name}: ${value}`).join('\n')

// 우클릭 메뉴의 [전문 통계]. 영상 왼쪽 위에 겹쳐 두고 0.5초마다 다시 잰다. 바뀔 때마다 읽으면 방해가 되므로 알림으로 보내지 않는다.
export default function PlayerStats({ onClose, ...source }: Source & { onClose: () => void }) {
  const [facts, setFacts] = useState(() => factsOf(source))
  const latest = useRef(source)
  useEffect(() => { latest.current = source })
  useEffect(() => {
    const timer = setInterval(() => setFacts(factsOf(latest.current)), 500)
    return () => clearInterval(timer)
  }, [])
  const buffered = bufferedOf(source.element)
  return (
    <div className="player-stats" role="region" aria-label="전문 통계">
      <button type="button" aria-label="전문 통계 닫기" onClick={onClose}><Icon name="close" /></button>
      <dl>
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{name === '받아 둔 영상' && buffered !== null && <span className="stats-bar" style={{ '--filled': `${Math.min(100, (buffered / 60) * 100)}%` } as CSSProperties} />}{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
