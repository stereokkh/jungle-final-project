import type { Near } from './types'

export type Rect = { left: number; top: number; right: number; bottom: number }

const EDGE = 0.02 // 화면 끝에서 띄우는 거리
const ROOM = 0.15 // 얼굴 네모보다 이만큼 넓게 비운다. 머리카락이 있는 위쪽은 두 배다
const SHOULDER = 0.8 // 얼굴 아래로 양옆에 얼굴 너비의 이만큼씩을 몸으로 어림한다
const GAP = 4 // 이어지는 두 줄 사이(px)
const MIDDLE = 0.08 // 누가 말하는지 모르는 줄은 화면 한가운데에서 이만큼 안에만 놓는다
const BODY = 0.6 // 몸을 덮는 자리에 매기는 벌점. 덮지 않는 자리가 아주 멀 때만 덮는다

const hits = (a: Rect, b: Rect) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top

// 얼굴을 덮지 않으면서 말하는 사람과 가장 가까운 자리. picture는 영상의 그림, floor는 재생 버튼 줄의 위쪽, taken은 이미 다른 것이 있는 곳이다.
// before는 같은 사람이 바로 앞에 한 말이다. 읽는 순서가 헷갈리지 않게, 비어 있으면 그 바로 밑에 놓는다.
// 누가 말하는지 모르면 사람들의 얼굴 높이로 화면 가운데에 놓는다. 가운데에 얼굴이나 몸이 있으면 null이다.
// 얼굴을 덮지 않는 자리가 없어도 null이다. 그림이 숨어 크기가 없거나, 얼굴도 말하는 사람의 자리도 모르면 찾을 것이 없어 null이다
export function nearSpot(near: Near, width: number, height: number, picture: Rect, floor: number, taken: Rect[], before?: Rect) {
  const [w, h] = [picture.right - picture.left, picture.bottom - picture.top]
  const known = near.x != null && near.y != null
  if (!(w > 0 && h > 0) || !(known || near.faces.length)) return null // 크기가 0이면 아래에서 한 걸음이 0이라 끝나지 않는다
  const raw = near.faces.map(([left, top, right, bottom]) => ({ left, top, right, bottom }))
  const faces = near.faces.map(([left, top, right, bottom]) => {
    const [mx, my] = [(right - left) * ROOM, (bottom - top) * ROOM]
    const side = (right - left) * SHOULDER * w
    const face = { left: picture.left + (left - mx) * w, top: picture.top + (top - my * 2) * h, right: picture.left + (right + mx) * w, bottom: picture.top + (bottom + my) * h }
    return { face, body: { left: face.left - side, top: face.bottom, right: face.right + side, bottom: picture.bottom } }
  })
  const to = known ? { x: near.x!, y: near.y! } : { x: 0.5, y: near.faces.reduce((sum, [, t, , b]) => sum + (t + b) / 2, 0) / near.faces.length }
  // 말하는 사람이 움직이며 생긴 얼굴 네모들을 하나로 묶고, 떨어져 있는 다른 사람의 얼굴은 더 가까운 자리를 피한다
  const mine = new Set<number>()
  if (known && raw.length > 1) {
    raw.forEach((f, i) => { if (f.left <= to.x && to.x <= f.right && f.top <= to.y && to.y <= f.bottom) mine.add(i) })
    if (!mine.size) {
      const centerDist = (f: Rect) => Math.hypot((f.left + f.right) / 2 - to.x, (f.top + f.bottom) / 2 - to.y)
      mine.add(raw.reduce((bestIdx, f, i) => (centerDist(f) < centerDist(raw[bestIdx]) ? i : bestIdx), 0))
    }
    let added = true
    while (added) {
      added = false
      raw.forEach((f, i) => {
        if (!mine.has(i) && [...mine].some((j) => hits(f, raw[j]))) {
          mine.add(i)
          added = true
        }
      })
    }
  }
  const others = known && raw.length > 1 ? raw.filter((_, i) => !mine.has(i)).map((f) => ({ x: (f.left + f.right) / 2, y: (f.top + f.bottom) / 2 })) : []
  const far = (box: Rect, at: { x: number; y: number }) =>
    Math.hypot(((box.left + box.right) / 2 - picture.left) / w - at.x, (((box.top + box.bottom) / 2 - picture.top) / h - at.y) * 0.6)
  const end = Math.min(picture.bottom - h * EDGE, floor)
  const blocked = (box: Rect) =>
    taken.some((other) => hits(box, other)) ||
    faces.some(({ face }) => hits(box, face)) ||
    others.some((other) => far(box, other) <= far(box, to))
  if (before) {
    const [left, top] = [(before.left + before.right - width) / 2, before.bottom + GAP]
    const box = { left, top, right: left + width, bottom: top + height }
    if (left >= picture.left && box.right <= picture.right && box.bottom <= end && !blocked(box)) return { left, top, cost: 0 }
  }
  let best: { left: number; top: number; cost: number } | null = null
  for (let top = picture.top + h * EDGE; top + height <= end; top += h * EDGE) {
    for (let left = picture.left + w * EDGE; left + width <= picture.right - w * EDGE; left += w * EDGE) {
      const box = { left, top, right: left + width, bottom: top + height }
      if (blocked(box)) continue
      const aside = (left + width / 2 - picture.left) / w - to.x
      const onBody = faces.some(({ body }) => hits(box, body))
      if (!known && (onBody || Math.abs(aside) > MIDDLE)) continue
      const cost = far(box, to) + (onBody ? BODY : 0)
      if (!best || cost < best.cost) best = { left, top, cost }
    }
  }
  return best
}
