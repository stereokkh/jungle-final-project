import { createContext, useContext, useEffect, useId, useRef } from 'react'
import type { Video } from '../data/types'

export type DialogName = 'mic' | 'quick' | 'create' | 'notices' | 'account' | 'shortcuts' | 'start' | 'explore' | 'barClosed'
// 마이크로 할 수 있는 말. 알아들은 말에 맞는 run을 부른다(features/voice/match.ts).
// quiet은 예시로 보여 주지 않는 말이다. 예) 2번 재생, 3번 재생
// 숫자가 바뀌는 말(30초 뒤로)은 numberOf로 숫자를 꺼내 run에 넘긴다.
export type VoiceCommand = { phrase: string; run: (value?: number) => void; quiet?: boolean; numberOf?: (heard: string) => number | undefined }

export type ToastAction = { label: string; run: () => void }
// own은 지금 보고 있는 영상의 메뉴, remove는 이 목록에서 빼는 항목
export type MenuOptions = { own?: boolean; remove?: { label: string; run: () => void } }

export type AppValue = {
  dialog: DialogName | null
  openDialog: (name: DialogName, anchor?: HTMLElement) => void // anchor를 주면 그 버튼 옆에 작은 메뉴로 연다
  askLogin: (reason: string) => void // 예) '구독하려면'. 직접 쓰지 말고 useMember를 쓴다
  openVideoMenu: (video: Video, anchor?: HTMLElement, options?: MenuOptions) => void
  share: (path: string, seconds?: number) => void // 주소를 복사하는 창. seconds는 보고 있던 시각이다
  saveTo: (video: Video) => void // 재생목록을 고르는 창
  toast: (text: string, action?: ToastAction) => void
  soon: (name: string) => void // 아직 만들지 않은 기능을 눌렀을 때
  setCommands: (owner: string, commands: VoiceCommand[]) => void
}

export const AppContext = createContext<AppValue | null>(null)

export function useApp() {
  const value = useContext(AppContext)
  if (!value) throw new Error('useApp은 AppLayout 안에서만 쓸 수 있다')
  return value
}

// 지금 화면에서만 통하는 말을 마이크 창에 더한다. 한 화면의 여러 곳에서 불러도 된다.
export function useVoiceCommands(commands: VoiceCommand[]) {
  const { setCommands } = useApp()
  const owner = useId()
  const latest = useRef(commands)
  useEffect(() => {
    latest.current = commands
  })

  const phrases = commands.map((command) => command.phrase).join('\n')
  useEffect(() => {
    if (!phrases) return
    setCommands(owner, phrases.split('\n').map((phrase, index) => ({ ...latest.current[index], phrase, run: (value) => latest.current[index].run(value) })))
    return () => setCommands(owner, [])
  }, [phrases, owner, setCommands])
}
