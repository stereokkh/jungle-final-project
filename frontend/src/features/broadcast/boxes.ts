import type { Box, Detection } from '../../data/broadcast'

export const MOST = 12 // 종류마다 넣을 수 있는 영역의 수. 서버와 같다
export const THIN = 0.006 // 서버는 0.004보다 얇은 영역을 받지 않는다
export const EMPTY: Detection = { ocr: [], pixel: [], object: null }

const keep = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// edge가 비었으면 통째로 옮기고, 아니면 그 변(l, t, r, b)만 옮긴다. 화면 밖으로는 나가지 않는다.
export function moveBox([left, top, right, bottom]: Box, edge: string, dx: number, dy: number): Box {
  if (!edge) {
    const x = keep(dx, -left, 1 - right)
    const y = keep(dy, -top, 1 - bottom)
    return [left + x, top + y, right + x, bottom + y]
  }
  return [
    edge.includes('l') ? keep(left + dx, 0, right - THIN) : left,
    edge.includes('t') ? keep(top + dy, 0, bottom - THIN) : top,
    edge.includes('r') ? keep(right + dx, left + THIN, 1) : right,
    edge.includes('b') ? keep(bottom + dy, top + THIN, 1) : bottom,
  ]
}

// 숫자로 적은 자리. 왼쪽과 위를 바꾸면 크기는 그대로 옮긴다.
export type Side = 'left' | 'top' | 'width' | 'height'
export function sideOf([left, top, right, bottom]: Box, side: Side) {
  return { left, top, width: right - left, height: bottom - top }[side]
}
export function withSide(box: Box, side: Side, value: number): Box {
  const change = value - sideOf(box, side)
  if (side === 'left') return moveBox(box, '', change, 0)
  if (side === 'top') return moveBox(box, '', 0, change)
  return side === 'width' ? moveBox(box, 'r', change, 0) : moveBox(box, 'b', 0, change)
}

// 서버(backend/src/modules/live/detection.py)가 이름을 다듬는 방법과 같다
const tidy = (name: string) => [...name.normalize('NFC').replace(/[[\]\p{C}]/gu, '').trim().replace(/\s+/g, ' ')].slice(0, 20).join('').trim()

// 이름이 비었거나 겹치면 서버가 받지 않는다. 저장하기 전에 화면이 먼저 알려 준다.
export function nameProblem(names: string[], index: number) {
  const name = tidy(names[index])
  if (!name) return '이름을 적어 주세요.'
  return names.some((other, at) => at !== index && tidy(other) === name) ? '같은 이름이 있습니다.' : ''
}

export function newName(names: string[], word: string) {
  let number = 1
  while (names.includes(`${word} ${number}`)) number += 1
  return `${word} ${number}`
}
