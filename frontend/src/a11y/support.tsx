import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react'

export type Support = { visual: boolean; hearing: boolean }

// 이 기기(localStorage)에만 저장한다. 장애와 관련된 정보라 서버로 보내지 않는다.
const STORAGE_KEY = 'audivia.support'

function load(): Support {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}')
    return { visual: saved.visual === true, hearing: saved.hearing === true }
  } catch {
    return { visual: false, hearing: false } // 저장소를 막아 둔 브라우저이거나 저장된 값이 깨진 경우
  }
}

const SupportContext = createContext<{ support: Support; setSupport: (next: Support) => void } | null>(null)

export function useSupport() {
  const value = useContext(SupportContext)
  if (!value) throw new Error('useSupport는 SupportProvider 안에서만 쓸 수 있다')
  return value
}

export function SupportProvider({ children }: { children: ReactNode }) {
  const [support, setSupport] = useState(load)

  useLayoutEffect(() => {
    // <html data-visual="on">으로 적어 두면 CSS만으로 글자와 버튼을 키울 수 있다.
    document.documentElement.dataset.visual = support.visual ? 'on' : 'off'
    document.documentElement.dataset.hearing = support.hearing ? 'on' : 'off'
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(support))
    } catch {
      // 저장하지 못해도 지금 화면에서는 그대로 쓸 수 있다.
    }
  }, [support])

  return <SupportContext value={{ support, setSupport }}>{children}</SupportContext>
}
