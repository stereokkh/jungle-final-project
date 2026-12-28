import { useCallback } from 'react'

// 영상이 나오는 자리. usePlayer가 만든 <video>를 옮겨 붙인다. 화면을 누르는 일은 PlayerFrame이 맡는다.
export default function VideoScreen({ element }: { element: HTMLVideoElement }) {
  const place = useCallback((node: HTMLDivElement | null) => { node?.append(element) }, [element])
  return <div ref={place} className="video-screen" />
}
