import { useCallback } from 'react'
import type { Player } from './types'

// 영상이 나오는 자리. usePlayer가 만든 <video>를 옮겨 붙인다.
// 화면을 누르면 멈추고 이어진다. 키보드와 스크린 리더는 같은 일을 재생 버튼으로 한다.
export default function VideoScreen({ element, player }: { element: HTMLVideoElement; player: Player }) {
  const place = useCallback((node: HTMLDivElement | null) => { node?.append(element) }, [element])
  return <div ref={place} className="video-screen" onClick={player.toggle} />
}
