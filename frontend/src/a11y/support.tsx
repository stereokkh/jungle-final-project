import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react'
import { announce } from './announce'

export type Support = {
  visual: boolean
  description: boolean // 음성 해설
  large: boolean // 크게 보기
  textSize: Size
  captionSize: Size
  highContrast: boolean
  hearing: boolean
  speechCaptions: boolean // 대사 자막
  soundCaptions: boolean // 효과음 자막
  letterByLetter: boolean // 대사가 말에 맞춰 한 글자씩 나옴
}
export type Size = 1 | 2 | 3
export type VisualOption = 'description' | 'large' | 'highContrast'
export type HearingOption = 'speechCaptions' | 'soundCaptions'

const DEFAULTS: Support = {
  visual: false, description: true, large: true, textSize: 2, captionSize: 2, highContrast: false,
  hearing: false, speechCaptions: true, soundCaptions: true, letterByLetter: false,
}

// 자막이 켜져 있을 때 그 종류를 보여 주는지. 대사와 효과음은 청각 지원의 세부 항목이라, 청각 지원이 꺼져 있으면 둘 다 보여 준다.
// 그때는 종류를 고르는 버튼이 없어서, 저장된 값을 따르면 자막이 왜 안 나오는지 알 수 없다.
export const showsCaption = (support: Support, name: HearingOption) => !support.hearing || support[name]

// 이 기기(localStorage)에만 저장한다. 장애와 관련된 정보라 서버로 보내지 않는다.
const STORAGE_KEY = 'audivia.support'

function load(): Support {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}')
    // 종류가 다른 값은 버린다. 예전에 저장한 값이 화면을 깨뜨리지 않게 하려는 것이다.
    const valid = Object.entries(DEFAULTS).filter(([name, value]) => typeof saved[name] === typeof value)
    return { ...DEFAULTS, ...Object.fromEntries(valid.map(([name]) => [name, saved[name]])) }
  } catch {
    return DEFAULTS // 저장소를 막아 둔 브라우저이거나 저장된 값이 깨진 경우
  }
}

function useSupportState() {
  const [support, setSupport] = useState(load)

  useLayoutEffect(() => {
    // <html data-*>에 적어 두면 CSS만으로 색과 크기를 바꿀 수 있다(base.css)
    const { dataset } = document.documentElement
    dataset.visual = support.visual ? 'on' : 'off'
    dataset.textSize = support.visual && support.large ? String(support.textSize) : '0'
    dataset.contrast = support.visual && support.highContrast ? 'high' : 'normal'
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(support))
    } catch {
      // 저장하지 못해도 지금 화면에서는 그대로 쓸 수 있다.
    }
  }, [support])

  function setVisual(on: boolean) {
    setSupport((old) => {
      // 세부 항목을 모두 꺼 둔 채로 켜면 아무것도 바뀌지 않으므로 기본 항목을 함께 켠다
      const nothing = !old.description && !old.large && !old.highContrast
      return { ...old, visual: on, ...(on && nothing ? { description: true, large: true } : {}) }
    })
    announce(on ? '시각 지원을 켰습니다. 음성 해설과 큰 버튼이 적용됩니다.' : '시각 지원을 껐습니다.')
  }

  function setHearing(on: boolean) {
    setSupport((old) => {
      const nothing = !old.speechCaptions && !old.soundCaptions
      return { ...old, hearing: on, ...(on && nothing ? { speechCaptions: true, soundCaptions: true } : {}) }
    })
    announce(on ? '청각 지원을 켰습니다. 시청과 라이브에 자막이 나옵니다.' : '청각 지원을 껐습니다.')
  }

  // 시각 지원이 꺼진 채로 세부 항목 하나를 켜면 그 항목만 켜진 시각 지원이 된다. 모두 끄면 시각 지원도 꺼진다.
  // 영상을 보다가 끌 때(whileWatching)는 화면이 통째로 바뀌지 않게 시각 지원을 켜 둔다.
  function toggleVisualOption(name: VisualOption, whileWatching = false) {
    setSupport((old) => {
      const now = old.visual ? old : { ...old, description: false, large: false, highContrast: false }
      const next = { ...now, [name]: !now[name] }
      return { ...next, visual: whileWatching || next.description || next.large || next.highContrast }
    })
  }

  function toggleHearingOption(name: HearingOption, whileWatching = false) {
    setSupport((old) => {
      const now = old.hearing ? old : { ...old, speechCaptions: false, soundCaptions: false }
      const next = { ...now, [name]: !now[name] }
      return { ...next, hearing: whileWatching || next.speechCaptions || next.soundCaptions }
    })
  }

  const toggleLetters = () => setSupport((old) => ({ ...old, letterByLetter: !old.letterByLetter }))

  const setSize = (name: 'textSize' | 'captionSize', size: Size) => setSupport((old) => ({ ...old, [name]: size }))

  return { support, setVisual, setHearing, toggleVisualOption, toggleHearingOption, toggleLetters, setSize }
}

const SupportContext = createContext<ReturnType<typeof useSupportState> | null>(null)

export function useSupport() {
  const value = useContext(SupportContext)
  if (!value) throw new Error('useSupport는 SupportProvider 안에서만 쓸 수 있다')
  return value
}

export function SupportProvider({ children }: { children: ReactNode }) {
  return <SupportContext value={useSupportState()}>{children}</SupportContext>
}
