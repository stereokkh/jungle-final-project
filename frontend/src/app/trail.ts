import { createTabStore } from '../shared/store'

// 이 탭에서 지나온 화면. 추천 영상을 따라 여러 번 넘어간 뒤에 소형 플레이어로 줄여도, 앞 영상이 아니라 그 앞의 목록 화면으로 돌아가게 한다.
const trail = createTabStore<string[]>('audivia.trail', [])
const now = () => (history.state as { idx?: number } | null)?.idx ?? 0 // 라우터가 적어 두는 방문 기록의 차례

export const WATCHING = /^\/(watch|live)\/./

export function leaveTrail(pathname: string) {
  const next = [...trail.get()]
  next[now()] = pathname
  trail.set(next)
}
// 영상이 아닌 마지막 화면까지 몇 번 뒤로 가야 하는지. 없으면(주소로 바로 열었으면) 0이다.
export function stepsToList() {
  const at = trail.get().findLastIndex((path, index) => index < now() && path && !WATCHING.test(path))
  return at < 0 ? 0 : at - now()
}
