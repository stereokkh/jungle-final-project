// 시각을 알려 주는 것. 플레이어와 자막 옵션의 본보기(LookDialog)가 이 모양이다
export type Clock = { getCurrentMs(): number; getState(): { paused: boolean }; on(name: 'play' | 'pause' | 'seek', listener: () => void): () => void }

// 재생하는 동안 화면을 그릴 때마다 지금 시각을 알려 준다. 멈추면 그대로 두고, 이동하면 새 시각을 한 번 알린다.
// 규칙은 I8의 "자막이 맞물리는 방법"을 따른다. 돌려주는 함수를 부르면 그만둔다.
export function followPlayer(player: Clock, show: (ms: number) => void) {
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
