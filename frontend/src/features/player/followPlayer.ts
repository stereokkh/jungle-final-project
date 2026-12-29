import type { Player } from './types'

// 재생하는 동안 화면을 그릴 때마다 지금 시각을 알려 준다. 멈추면 그대로 두고, 이동하면 새 시각을 한 번 알린다.
// 규칙은 I8의 "자막이 맞물리는 방법"을 따른다. 돌려주는 함수를 부르면 그만둔다.
export function followPlayer(player: Player, show: (ms: number) => void) {
  let frame = 0
  const follow = () => {
    cancelAnimationFrame(frame)
    show(player.getCurrentMs())
    if (!player.getState().paused) frame = requestAnimationFrame(follow)
  }
  follow()
  const offs = [
    player.on('play', follow),
    player.on('seek', () => show(player.getCurrentMs())),
    player.on('pause', () => cancelAnimationFrame(frame)),
  ]
  return () => {
    cancelAnimationFrame(frame)
    offs.forEach((off) => off())
  }
}
