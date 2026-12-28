import { useEffect, useState } from 'react'
import type { Video } from '../../data/types'
import { attachHls } from './attachHls'
import { createPlayer } from './createPlayer'
import { closeMini, mini } from './mini'
import { SampleMedia } from './SampleMedia'

const DAY = 86_400_000 // 예시 라이브는 끝나지 않는다
const SAMPLE_QUALITIES = [720, 360] // 서버가 만들기로 한 화질(#79)

// <video>를 리액트 바깥에서 만든다. 시각 지원을 켜고 끄면 화면 배치가 통째로 바뀌는데,
// 리액트가 만들면 그때마다 영상이 새로 생겨 처음부터 다시 재생된다.
export function createFor(video: Video) {
  if (video.playback_url === null) {
    return { player: createPlayer(new SampleMedia(video.live ? DAY : video.duration_ms), async (_, __, onQualities) => onQualities(SAMPLE_QUALITIES, () => {})), element: null }
  }
  const element = document.createElement('video')
  element.playsInline = true
  element.preload = 'none'
  if (video.thumbnail_url) element.poster = video.thumbnail_url
  keepOwnControls(element)
  return { player: createPlayer(element, attachHls(element, video.playback_url)), element }
}

// 브라우저 기본 컨트롤이 우리 컨트롤 위에 겹치지 않게 한다.
// 크롬은 영상을 우클릭하면 [모든 제어 기능 표시]가 있어서, 켜면 controls가 붙어 재생·음량·전체 화면 버튼이 두 겹이 된다.
// 영상 위의 우클릭 메뉴를 막고, 그래도 controls가 붙으면(확장 프로그램 등) 바로 뗀다.
// 영상은 Tab으로 닿지 않고 조작은 모두 PlayerFrame의 버튼과 단축키가 맡으므로, 키보드와 스크린 리더 사용은 바뀌지 않는다.
function keepOwnControls(element: HTMLVideoElement) {
  element.controls = false
  element.addEventListener('contextmenu', (event) => event.preventDefault())
  new MutationObserver(() => { if (element.controls) element.controls = false }).observe(element, { attributes: true, attributeFilter: ['controls'] })
}

// 영상 하나의 플레이어. 다른 영상으로 가면 화면을 새로 그린다(WatchPage의 key).
// held는 마이크로 듣거나 질문에 답하는 동안 참이다. 그동안 멈추고, 보고 있었으면 끝난 뒤에 이어서 재생한다.
export function usePlayer(video: Video, autoplay: boolean, held: boolean) {
  // 소형 플레이어로 보던 영상이면 그대로 넘겨받아 끊기지 않게 한다
  const [{ player, element, taken }] = useState(() => {
    const held = mini.get()
    return held?.video.video_id === video.video_id ? { ...held, taken: true } : { ...createFor(video), taken: false }
  })
  // 화면을 떠날 때 이어서 재생하지 않도록, 아래의 destroy보다 먼저 정리되게 위에 둔다
  useEffect(() => {
    if (!held || player.getState().paused) return
    player.pause()
    return () => void player.play()
  }, [held, player])
  useEffect(() => {
    if (mini.get()?.player === player) mini.set(null)
    else closeMini() // 다른 영상을 열면 소형 플레이어는 닫는다
    if (autoplay && !taken) void player.play()
    return () => { if (mini.get()?.player !== player) player.destroy() }
  }, [player, autoplay, taken])
  return { player, element, taken }
}
