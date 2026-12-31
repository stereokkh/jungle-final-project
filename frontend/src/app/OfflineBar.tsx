import { useEffect, useRef, useSyncExternalStore } from 'react'
import { announce } from '../a11y/announce'
import Icon from '../shared/Icon'
import { useApp } from './AppContext'

const TEXT = '인터넷 연결이 끊겼습니다. 연결을 확인해 주세요.'

function subscribe(listener: () => void) {
  addEventListener('online', listener)
  addEventListener('offline', listener)
  return () => {
    removeEventListener('online', listener)
    removeEventListener('offline', listener)
  }
}

// 인터넷이 끊긴 동안 화면 아래에 보이는 줄. 이어지면 사라지고 짧게 알린다.
// 받지 못한 것을 저절로 다시 받지는 않는다. 화면마다 있는 [다시 시도]를 누른다(docs/ux-messages.md 2장).
export default function OfflineBar() {
  const online = useSyncExternalStore(subscribe, () => navigator.onLine)
  const { toast } = useApp()
  const told = useRef(true)
  useEffect(() => {
    if (told.current === online) return
    told.current = online
    if (online) toast('인터넷에 다시 연결됐습니다.')
    else announce(TEXT) // 대화 상자나 전체 화면이 열려 있으면 그 안의 알림 영역에 쓴다
  }, [online, toast])
  return online ? null : <p className="offline"><Icon name="offline" />{TEXT}</p>
}
