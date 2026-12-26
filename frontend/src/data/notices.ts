import { useCallback } from 'react'
import { createStore } from '../shared/store'
import { countOf } from './format'
import { NOTICES, type Notice } from './sample'
import { useViewer } from './ViewerProvider'

// 화면을 열어 둔 동안 새로 온 알림. 알림 API가 생기면 서버가 보낸 것을 여기에 넣는다.
export const arrived = createStore<{ list: Notice[]; unseen: number }>({ list: [], unseen: 0 })
export function arrive(notice: Notice) {
  const { list, unseen } = arrived.get()
  if (!list.some(({ id }) => id === notice.id)) arrived.set({ list: [notice, ...list], unseen: unseen + 1 })
}

// 종을 눌렀을 때 보이는 알림. 채널 옆의 종, 알림 설정, 숨긴 알림을 반영한다. 알림 API가 생기면 서버가 거른다.
export function useNotices() {
  const { signedIn, notice, bells, noticeOptions, subscribed, hiddenNotices, setNotice } = useViewer()
  const { list, unseen } = arrived.use()
  const wanted = ({ id, option, channel, everything }: Notice) => {
    if (hiddenNotices.includes(id) || !noticeOptions[option]) return false
    if (option !== 'subscriptions') return true
    const bell = bells[channel] ?? 'custom'
    return subscribed.includes(channel) && bell !== 'none' && (bell === 'all' || !everything)
  }
  const fresh = signedIn ? list.filter(wanted) : []
  const old = signedIn ? NOTICES.filter(wanted) : []
  const held = Math.min(unseen, fresh.length) // 화면을 연 뒤에 와서 아직 보지 않은 것
  // 목록을 열면 모두 본 것으로 한다
  const see = useCallback(() => {
    setNotice('read')
    arrived.set({ ...arrived.get(), unseen: 0 })
  }, [setNotice])
  return { notices: [...fresh, ...old], fresh, held, unread: held + (notice === 'read' ? 0 : old.length), see }
}

export const badgeOf = (count: number) => (count > 9 ? '9+' : countOf(count))
