import { useViewer } from '../data/ViewerProvider'
import { useApp } from './AppContext'

// 로그인해야 할 수 있는 일. 로그인하지 않았으면 왜 필요한지 알려 주는 창을 연다.
// 예) member('구독하려면', () => toggle('subscribed', channel))
export function useMember() {
  const { signedIn } = useViewer()
  const { askLogin } = useApp()
  return (reason: string, run: () => void) => (signedIn ? run() : askLogin(reason))
}
