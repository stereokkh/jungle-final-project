import { useLayoutEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

// 화면이 자기 버튼을 큰 마이크 바로 위에 붙일 때 쓴다(라이브의 후원 버튼)
export default function PageBottom({ children }: { children: ReactNode }) {
  const [place, setPlace] = useState<HTMLElement | null>(null)
  useLayoutEffect(() => setPlace(document.getElementById('page-bottom')), [])
  return place && createPortal(children, place)
}
