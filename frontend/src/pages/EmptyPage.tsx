import type { ReactNode } from 'react'
import { usePage } from '../a11y/usePage'

// 아직 내용이 없는 화면. 제목과 들어갈 내용만 알려 준다.
export default function EmptyPage({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  const titleRef = usePage(title)
  return (
    <>
      <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
      <p>{text}</p>
      {children}
    </>
  )
}
