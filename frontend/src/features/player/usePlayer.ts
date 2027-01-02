import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Video } from '../../data/types'
import { attachHls } from './attachHls'
import { createPlayer } from './createPlayer'
import { closeMini, mini } from './mini'
import { SampleMedia } from './SampleMedia'

const DAY = 86_400_000 // 예시 라이브는 끝나지 않는다
const SAMPLE_QUALITIES = [720, 360] // 서버가 만들기로 한 화질(#79)

// <video>를 리액트 바깥에서 만든다. 시각 지원을 켜고 끄면 화면 배치가 통째로 바뀌는데,
// 리액트가 만들면 그때마다 영상이 새로 생겨 처음부터 다시 재생된다.
// preview면 카드의 미리보기라서 가장 낮은 화질로 조금만 받는다.
export function createFor(video: Video, preview = false) {
  if (video.playback_url === null) {
    return { player: createPlayer(new SampleMedia(video.live ? DAY : video.duration_ms), async (_, __, onQualities) => onQualities(SAMPLE_QUALITIES, () => {})), element: null }
  }
  const element = document.createElement('video')
  element.playsInline = true
  element.preload = 'none'
  if (video.thumbnail_url) element.poster = video.thumbnail_url
  keepOwnControls(element)
  const live = Boolean(video.live) && !preview
  if (live) void import('hls.js').catch(() => {}) // 재생을 누른 뒤에 받기 시작하면 아이폰이 소리 나는 재생을 막을 수 있다
  return { player: createPlayer(element, attachHls(element, video.playback_url, preview, live)), element }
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

// 떠나서 간 화면에서 이어 재생할지. 다른 영상이나 라이브, 소형 플레이어가 없는 스튜디오와 시작 화면, 로그인으로 가면 끝낸다.
// 화면이 떠날 때는 주소가 이미 새 화면의 것이다(HashRouter).
const keepsPlaying = () => !/^#\/(watch\/|live\/|studio|start|login|signup)/.test(window.location.hash)

// 영상 하나의 플레이어. 다른 영상으로 가면 화면을 새로 그린다(WatchPage의 key).
// carry가 참이면 재생하는 중에 홈 같은 다른 화면으로 가도 소형 플레이어로 이어서 재생한다.
// held는 마이크로 듣거나 질문에 답하는 동안 참이다. 그동안 멈추고, 보고 있었으면 끝난 뒤에 이어서 재생한다.
export function usePlayer(video: Video, autoplay: boolean, held: boolean, carry = false) {
  // 소형 플레이어로 보던 영상이면 그대로 넘겨받아 끊기지 않게 한다
  const [{ player, element, taken }] = useState(() => {
    const held = mini.get()
    return held?.video.video_id === video.video_id ? { ...held, taken: true } : { ...createFor(video), taken: false }
  })
  const carried = useRef(carry)
  useLayoutEffect(() => { carried.current = carry })
  // 문서에서 한 번이라도 떨어지면 브라우저가 영상을 멈춘다. 이 화면이 지워지기 전에(useLayoutEffect) 문서의 끝으로 옮겨 두면, 바로 뒤에 소형 플레이어가 가져간다.
  useLayoutEffect(() => () => {
    if (mini.get() || !carried.current || player.getState().paused || !keepsPlaying()) return
    if (element) document.body.append(element)
    mini.set({ video, player, element })
  }, [video, player, element])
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
