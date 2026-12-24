import { useEffect, useState } from 'react'
import type { Video } from '../../data/types'
import { attachHls } from './attachHls'
import { createPlayer } from './createPlayer'
import { SampleMedia } from './SampleMedia'

// <video>를 리액트 바깥에서 만든다. 시각 지원을 켜고 끄면 화면 배치가 통째로 바뀌는데,
// 리액트가 만들면 그때마다 영상이 새로 생겨 처음부터 다시 재생된다.
function create(video: Video) {
  if (video.playback_url === null) {
    return { player: createPlayer(new SampleMedia(video.duration_ms), async () => () => {}), element: null }
  }
  const element = document.createElement('video')
  element.playsInline = true
  element.preload = 'none'
  if (video.thumbnail_url) element.poster = video.thumbnail_url
  return { player: createPlayer(element, attachHls(element, video.playback_url)), element }
}

// 영상 하나의 플레이어. 다른 영상으로 가면 화면을 새로 그린다(WatchPage의 key).
// held는 마이크로 듣거나 질문에 답하는 동안 참이다. 그동안 멈추고, 보고 있었으면 끝난 뒤에 이어서 재생한다.
export function usePlayer(video: Video, autoplay: boolean, held: boolean) {
  const [{ player, element }] = useState(() => create(video))
  // 화면을 떠날 때 이어서 재생하지 않도록, 아래의 destroy보다 먼저 정리되게 위에 둔다
  useEffect(() => {
    if (!held || player.getState().paused) return
    player.pause()
    return () => void player.play()
  }, [held, player])
  useEffect(() => {
    if (autoplay) void player.play()
    return player.destroy
  }, [player, autoplay])
  return { player, element }
}
