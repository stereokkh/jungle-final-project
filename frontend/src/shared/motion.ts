import { useEffect, useRef, useState } from 'react'

// 움직임을 만드는 도구. 시간과 빠르기는 유튜브를 실제로 재서 맞췄다(2026-12-31).
// CSS로 적은 움직임은 [움직임 줄이기]에서 base.css가 모두 없애므로, 코드로 움직이는 것만 여기서 직접 확인한다.
export const still = () => document.documentElement.dataset.motion === 'less'

// 닫히는 모습을 보여 준다. 진짜는 바로 지워서 초점과 화면 낭독기가 기다리지 않게 하고,
// 누를 수도 읽을 수도 없는 본을 남겨 그것만 움직인 뒤 지운다. 모양은 motion.css의 .leaving이 정한다.
export function leaveBehind(node: HTMLElement, ms: number, parent: ParentNode = document.body) {
  if (still()) return
  const copy = document.createElement('div') // <dialog>를 그대로 본뜨면 닫힌 창이라 보이지 않는다
  copy.className = `${node.className} leaving`
  copy.style.cssText = node.style.cssText
  copy.append(...node.cloneNode(true).childNodes)
  // 본뜬 영상은 비어 있으므로 마지막 장면을 그려 넣는다
  const films = [...node.querySelectorAll('video')]
  copy.querySelectorAll('video').forEach((film, index) => {
    const picture = document.createElement('canvas')
    picture.width = films[index].videoWidth
    picture.height = films[index].videoHeight
    if (picture.width > 0) picture.getContext('2d')?.drawImage(films[index], 0, 0)
    film.replaceWith(picture)
  })
  quiet(copy)
  parent.append(copy)
  setTimeout(() => copy.remove(), ms)
}

// 본은 눈으로만 본다. 이름이 같은 라디오 버튼이 함께 있으면 진짜의 고른 값이 풀리므로 name도 뗀다
export function quiet(copy: HTMLElement) {
  copy.querySelectorAll('[id], [name]').forEach((part) => { part.removeAttribute('id'); part.removeAttribute('name') })
  copy.inert = true
  copy.ariaHidden = 'true'
}

// 옆으로 넘기는 줄(카테고리, 영상 줄)을 화살표로 넘길 때 쓴다. 유튜브는 0.15초 동안 빠르게 갔다가 천천히 멈춘다.
export function slideBy(row: HTMLElement, amount: number, ms = 150) {
  const from = row.scrollLeft
  const to = Math.max(0, Math.min(row.scrollWidth - row.clientWidth, from + amount))
  if (still() || document.hidden) return void (row.scrollLeft = to)
  const began = performance.now()
  row.style.scrollSnapType = 'none' // 움직이는 동안 제자리로 끌어당기지 않게 한다
  const step = (now: number) => {
    const t = Math.min(1, Math.max(0, (now - began) / ms))
    row.scrollLeft = from + (to - from) * (1 - (1 - t) ** 4)
    if (t < 1) requestAnimationFrame(step)
    else row.style.scrollSnapType = ''
  }
  requestAnimationFrame(step)
}

const DIM = 150 // 흐려 두는 시간(ms)

// 카테고리처럼 위의 버튼으로 아래 목록을 바꿀 때 쓴다. 고르면 버튼은 바로 바뀌고, 목록은 잠깐 흐려졌다가 새 목록이 하나씩 나타난다.
// shown으로 목록을 만들고, 목록을 감싼 곳에 className을 준다. instant면 움직이지 않고 바로 바꾼다(움직임 줄이기).
export function useSwap<T>(chosen: T, instant: boolean): { shown: T; className: string | undefined } {
  const [shown, setShown] = useState(chosen)
  const [moved, setMoved] = useState(false)
  const now = useRef(chosen)
  useEffect(() => {
    if (now.current === chosen) return
    now.current = chosen
    if (instant) return setShown(chosen)
    setMoved(true)
    const timer = setTimeout(() => setShown(chosen), DIM)
    return () => { clearTimeout(timer); now.current = shown }
  }, [chosen, instant])
  if (instant) return { shown: chosen, className: undefined }
  return { shown, className: shown !== chosen ? 'swap-out' : moved ? 'swap-in' : undefined }
}
