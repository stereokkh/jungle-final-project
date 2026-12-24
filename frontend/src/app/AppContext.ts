import { createContext, useContext, useEffect, useRef } from 'react'
import type { Video } from '../data/types'

export type DialogName = 'mic' | 'quick' | 'create' | 'notices' | 'account'
// 마이크로 할 수 있는 말. 음성 인식(#78)이 붙으면 알아들은 말에 맞는 run을 부른다.
export type VoiceCommand = { phrase: string; run: () => void }

export type AppValue = {
  dialog: DialogName | null
  openDialog: (name: DialogName) => void
  askLogin: (reason: string) => void // 예) '구독하려면'. 직접 쓰지 말고 useMember를 쓴다
  openVideoMenu: (video: Video) => void
  toast: (text: string) => void
  soon: (name: string) => void // 아직 만들지 않은 기능을 눌렀을 때
  setCommands: (commands: VoiceCommand[]) => void
}

export const AppContext = createContext<AppValue | null>(null)

export function useApp() {
  const value = useContext(AppContext)
  if (!value) throw new Error('useApp은 AppLayout 안에서만 쓸 수 있다')
  return value
}

// 지금 화면에서만 통하는 말을 마이크 창에 더한다. 첫 번째 말은 큰 마이크 옆에 예시로 보인다.
export function useVoiceCommands(commands: VoiceCommand[]) {
  const { setCommands } = useApp()
  const latest = useRef(commands)
  useEffect(() => {
    latest.current = commands
  })

  const phrases = commands.map((command) => command.phrase).join('\n')
  useEffect(() => {
    if (!phrases) return
    setCommands(phrases.split('\n').map((phrase, index) => ({ phrase, run: () => latest.current[index].run() })))
    return () => setCommands([])
  }, [phrases, setCommands])
}
