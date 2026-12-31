import { useEffect, useLayoutEffect, useRef } from 'react'

const TOP = 4 // 자막과 영상 위쪽 끝 사이에 남기는 거리(px)
const STEP = 0.05
const LEAST = 0.5 // 고른 크기의 절반보다는 줄이지 않는다

// 자막이 길어서 영상 위로 넘치면 다 보일 때까지 글자를 줄인다. 들어가는 자막은 고른 크기 그대로다.
// 버튼이 숨으면 자막이 내려가 자리가 늘지만, 그때마다 크기가 바뀌지 않게 버튼이 보일 때의 자리로 잰다(offsetTop은 translate를 세지 않는다).
export function useFitCaptions() {
  const ref = useRef<HTMLDivElement>(null)
  function fit() {
    const captions = ref.current
    if (!captions) return // 다른 화면으로 가는 순간에 크기가 바뀌면 이미 사라진 뒤다
    const player = captions.closest<HTMLElement>('.player')!
    const moved = captions.querySelector<HTMLElement>('.caption-box.moved')
    const bottom = parseFloat(getComputedStyle(captions).paddingBottom)
    // 옮긴 자막은 버튼 줄 위까지, 원래 자리의 자막은 그 자리에서 위쪽 끝까지 쓸 수 있다
    const room = (moved ? player.querySelector<HTMLElement>('.player-bar')!.offsetTop : captions.offsetTop + captions.offsetHeight - bottom) - TOP
    const height = () => (moved ? moved.offsetHeight : captions.offsetHeight - bottom)
    let scale = 1
    captions.style.setProperty('--caption-fit', '1')
    while (height() > room && scale > LEAST) {
      scale -= STEP
      captions.style.setProperty('--caption-fit', scale.toFixed(2))
    }
  }
  useLayoutEffect(fit) // 줄이 바뀔 때마다 그려지기 전에 맞춘다
  // 화면 크기가 바뀌거나 글꼴을 뒤늦게 받아 줄이 길어져도 다시 맞춘다
  const fitRef = useRef(fit)
  useLayoutEffect(() => { fitRef.current = fit })
  useEffect(() => {
    const watcher = new ResizeObserver(() => fitRef.current())
    watcher.observe(ref.current!)
    watcher.observe(ref.current!.closest('.player')!)
    return () => watcher.disconnect()
  }, [])
  return ref
}
