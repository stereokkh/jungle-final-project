import { useEffect } from 'react'
import { createStore } from '../shared/store'
import { fetchMyChannel } from './api'
import { session } from './session'
import type { Video } from './types'
import { onFailure } from './ViewerProvider'

// 로그인한 사람의 채널. 여러 화면이 함께 쓰므로 토큰마다 한 번만 받는다.
// 채널을 알려 주는 API가 없어서 내가 올린 영상에서 찾는다. 그래서 영상을 하나도 올리지 않았으면 null이다.
const mine = createStore<{ token: string; channel: Video['channel'] | null } | null>(null)
let asked: string | undefined

// undefined는 아직 모른다는 뜻이다. 영상을 처음 올린 뒤에도 알 수 있게, 채널이 없었으면 화면을 열 때마다 다시 받는다.
export function useMyChannel() {
  const token = session.use()?.token
  const known = mine.use()
  useEffect(() => {
    if (!token || asked === token || (mine.get()?.token === token && mine.get()!.channel)) return
    asked = token
    fetchMyChannel(token).then((channel) => mine.set({ token, channel }), onFailure).finally(() => { asked = undefined })
  }, [token])
  return known && known.token === token ? known.channel : undefined
}
