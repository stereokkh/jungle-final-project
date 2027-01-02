import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react'
import { useMedia } from '../app/useMedia'
import { captionSizeBy } from '../features/player/captionStyle'
import { FIRST_LOOK, readLook, type CaptionLook } from '../features/sound/look'
import { createStore } from '../shared/store'
import { AFTER_FOCUS, announce } from './announce'

export type Size = 1 | 2 | 3
export type CaptionKind = 'speech' | 'sound' | 'all' // 대사만, 소리만, 대사와 소리
export const showsSpeech = (kind: CaptionKind) => kind !== 'sound'
export const showsSounds = (kind: CaptionKind) => kind !== 'speech'
export type CaptionColor = 'white' | 'yellow' | 'cyan' | 'green' | 'orange' | 'pink' | 'violet' | 'blue'
export type CaptionFont = 'pretendard' | 'maruburi' | 'nanum-square-round' | 'hakgyo-dunggeunmiso'
export type CaptionPlace = 'bottom' | 'speaker' // 아래, 말하는 사람 옆
export type Theme = 'auto' | 'light' | 'dark'
// 설정 화면과 빠른 설정이 함께 쓰는 고르는 값
export const TEXT_SIZES: { value: Size; label: string }[] = [{ value: 1, label: '보통' }, { value: 2, label: '크게' }, { value: 3, label: '아주 크게' }]
export const THEMES: { value: Theme; label: string }[] = [
  { value: 'auto', label: '기기 설정대로' }, { value: 'light', label: '밝게' }, { value: 'dark', label: '어둡게' },
]
// 시각 지원의 첫 화면. ask는 아직 고르지 않은 것이다. PC는 한 번 묻고, 휴대폰은 묻지 않고 큰 버튼 화면을 보여 준다.
export type Start = 'ask' | 'home' | 'buttons'

export type Support = {
  visual: boolean // 시각 지원 화면
  description: boolean // 해설
  start: Start
  textSize: Size
  textRaised: boolean // 시각 지원을 켜면서 글자를 저절로 키웠는지. 끌 때 되돌린다
  highContrast: boolean
  contrastChosen: boolean // 고대비를 직접 켜거나 껐는지. 고르기 전에는 기기 설정을 따른다
  theme: Theme
  lessMotion: boolean // 움직임 줄이기. 꺼 두면 기기 설정을 따른다
  captions: boolean // 자막(CC)
  captionKind: CaptionKind
  captionSize: number // 자막 글자 크기(px). 18~40(captionStyle.ts)
  captionColor: CaptionColor
  captionFont: CaptionFont
  captionBack: number // 자막 배경의 진하기(%)
  captionLook: CaptionLook // 자막 옵션(프리셋, 커스텀, 소리마다 바꾼 것)
  captionPlace: CaptionPlace // 대사가 뜨는 자리
  letterByLetter: boolean // 대사가 말에 맞춰 한 글자씩 나온다
  pauseAway: boolean // 다른 탭이나 창으로 가서 화면이 보이지 않으면 영상을 멈춘다
  autoplay: boolean // 영상이 끝나면 다음 영상을 재생한다
  visualAutoplay: boolean // 시각 지원의 다음 영상 자동재생. 소리가 저절로 나는 일이라 직접 켠 사람에게만 한다(KWCAG 5.4.2). 그래서 위의 것과 따로 두고 꺼 둔 채로 시작한다
  previews: boolean // 카드에 마우스를 올리면 소리 없이 미리 재생한다
  barClosed: boolean // 홈의 보기 지원 줄을 닫았는지
  giftAloud: boolean // 라이브에 후원이 오면 화면 낭독기로 읽어 준다
  whileWatching: 'gather' | 'now' | 'off' // 시각 지원: 영상을 보는 중에 온 알림을 모았다가, 바로, 또는 알리지 않는다
  daily: boolean // 시각 지원: 라이브가 아닌 알림은 하루에 한 번 모아 받는다
}
export type SupportOption = { [K in keyof Support]: Support[K] extends boolean ? K : never }[keyof Support]

// 시각 지원을 켰을 때 알리는 말. 해설은 아직 없는 영상이 많으므로 완성된 영상에서만 나온다고 알린다
export const VISUAL_ON = '시각 지원을 켰습니다. 글자와 버튼이 커지고, 해설이 완성된 영상에서는 해설이 나옵니다.'

const DEFAULTS: Support = {
  visual: false, description: false, start: 'ask', textSize: 1, textRaised: false, highContrast: false, contrastChosen: false, theme: 'auto', lessMotion: false,
  captions: false, captionKind: 'all', captionSize: 22, captionColor: 'white', captionBack: 75, captionLook: FIRST_LOOK, captionPlace: 'bottom', letterByLetter: false, pauseAway: false,
  autoplay: true, visualAutoplay: false, previews: true, barClosed: false, giftAloud: true, whileWatching: 'gather', daily: false,
  captionFont: 'pretendard',
}

// 이 기기(localStorage)에만 저장한다. 장애와 관련된 정보라 서버로 보내지 않는다.
const STORAGE_KEY = 'audivia.support'
const CAPTION_SIZE_KEY = 'audivia.captionSizes' // 자막 글자 크기 이름을 바꾼 뒤에 저장한 값인지

function load(): Support {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}')
    // 12월 28일에 자막 글자 크기를 보통·크게·아주 크게에서 작게·보통·크게로 바꾸었다. 그 전에 저장한 값은 한 칸 올려 같은 크기에 가깝게 둔다
    if (localStorage.getItem(CAPTION_SIZE_KEY) !== '2') {
      if (typeof saved.captionSize === 'number') saved.captionSize = Math.min(3, saved.captionSize + 1)
      localStorage.setItem(CAPTION_SIZE_KEY, '2')
    }
    // 기기 설정을 따르기 전에 고대비를 켜 둔 사람은 이미 고른 것이다
    if (saved.highContrast === true) saved.contrastChosen = true
    // 작게·보통·크게(1~3)로 저장한 값은 그때의 크기(px)로 바꾼다
    saved.captionSize = { 1: 18, 2: 22, 3: 28 }[saved.captionSize as number] ?? saved.captionSize
    // 고를 수 있는 크기(18~40)를 벗어난 값은 가장 가까운 크기로 맞춘다
    if (typeof saved.captionSize === 'number') saved.captionSize = captionSizeBy(saved.captionSize, 0)
    // 종류가 다른 값은 버린다. 예전에 저장한 값이 화면을 깨뜨리지 않게 하려는 것이다.
    const valid = Object.entries(DEFAULTS).filter(([name, value]) => typeof saved[name] === typeof value)
    return { ...DEFAULTS, ...Object.fromEntries(valid.map(([name]) => [name, saved[name]])), captionLook: readLook(saved.captionLook) }
  } catch {
    return DEFAULTS // 저장소를 막아 둔 브라우저이거나 저장된 값이 깨진 경우
  }
}

function useSupportState() {
  const [saved, setSupport] = useState(load)
  const deviceDark = useMedia('(prefers-color-scheme: dark)')
  const deviceLessMotion = useMedia('(prefers-reduced-motion: reduce)')
  const deviceContrast = useMedia('(prefers-contrast: more)')
  const support = saved.contrastChosen ? saved : { ...saved, highContrast: deviceContrast }
  const dark = support.theme === 'dark' || (support.theme === 'auto' && deviceDark)

  const { highContrast } = support

  useLayoutEffect(() => {
    // <html data-*>에 적어 두면 CSS만으로 색과 크기를 바꿀 수 있다(base.css)
    const { dataset } = document.documentElement
    dataset.visual = saved.visual ? 'on' : 'off'
    dataset.textSize = String(saved.textSize)
    dataset.contrast = highContrast ? 'high' : 'normal'
    dataset.theme = dark ? 'dark' : 'light'
    dataset.motion = saved.lessMotion || deviceLessMotion ? 'less' : 'full'
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(saved))
    } catch {
      // 저장하지 못해도 지금 화면에서는 그대로 쓸 수 있다.
    }
  }, [saved, highContrast, dark, deviceLessMotion])

  const change = (changes: Partial<Support>) => setSupport((old) => ({ ...old, ...changes }))
  const toggle = (name: SupportOption) => {
    if (name === 'highContrast') return change({ highContrast: !highContrast, contrastChosen: true })
    setSupport((old) => ({ ...old, [name]: !old[name] }))
  }

  // 시각 지원을 켜면 해설과 큰 글자도 함께 켠다. 글자 크기를 이미 키운 사람의 값은 건드리지 않는다.
  // told는 뒤이어 여는 창이 켜졌다고 알려 주는 것이다. 창이 열리면 창 바깥의 알림은 읽히지 않는다(#360).
  function setVisual(on: boolean, { told = false } = {}) {
    setSupport((old) => {
      if (old.visual === on) return old
      const raised = on && old.textSize === 1
      return { ...old, visual: on, description: on, textRaised: raised, textSize: raised ? 2 : !on && old.textRaised ? 1 : old.textSize }
    })
    if (!told) setTimeout(() => announce(on ? VISUAL_ON : '시각 지원을 껐습니다.'), AFTER_FOCUS)
  }

  // 자막을 끄거나, 대사만, 소리만, 대사와 소리 가운데 하나로 켠다. 끄더라도 고른 종류는 남아서 CC를 다시 누르면 그대로 나온다.
  function setCaptions(kind: CaptionKind | null) {
    change(kind ? { captions: true, captionKind: kind } : { captions: false })
  }

  return {
    support,
    setVisual,
    setCaptions,
    toggle,
    change,
    lessMotion: support.lessMotion || deviceLessMotion, // 움직이는 것을 새로 그리는 곳에서 본다
    setTextSize: (textSize: Size) => change({ textSize, textRaised: false }),
  }
}

// 시각 지원에서 큰 버튼 시작 화면을 쓰고 있는지. 쓰는 동안에는 로고가 홈이 아니라 시작 화면으로 간다(TopBar).
// 시작 화면을 큰 버튼으로 골랐거나, 이번에 큰 버튼 화면을 열었으면 참이다. 탭을 닫으면 잊는다.
const USED_START_KEY = 'audivia.usedStart'
const startStore = createStore((() => { try { return sessionStorage.getItem(USED_START_KEY) === '1' } catch { return false } })())
export const usedStart = {
  ...startStore,
  set(used: boolean) {
    startStore.set(used)
    try { sessionStorage.setItem(USED_START_KEY, used ? '1' : '') } catch { /* 저장하지 못해도 이번 화면에서는 쓴다 */ }
  },
}
// 저장된 설정. 리액트 밖에서 만드는 플레이어(소형 플레이어의 다음 영상)가 처음 값을 정할 때 쓴다.
export const savedSupport = (): Support => load()

export const startsWithButtons = ({ visual, start }: Support, mobile: boolean) => visual && (start === 'buttons' || (start === 'ask' && mobile))

const SupportContext = createContext<ReturnType<typeof useSupportState> | null>(null)

export function useSupport() {
  const value = useContext(SupportContext)
  if (!value) throw new Error('useSupport는 SupportProvider 안에서만 쓸 수 있다')
  return value
}

export function SupportProvider({ children }: { children: ReactNode }) {
  return <SupportContext value={useSupportState()}>{children}</SupportContext>
}
