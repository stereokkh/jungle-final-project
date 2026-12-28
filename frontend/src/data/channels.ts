import { USE_SAMPLE } from './api'
import { CHANNELS } from './sample'

// 구독한 채널. 채널 API가 아직 없어서, 서버에 연결했을 때는 구독한 이름만 보여 준다.
export const channelsOf = (subscribed: string[]) =>
  USE_SAMPLE ? CHANNELS.filter(({ name }) => subscribed.includes(name)) : subscribed.map((name) => ({ name, live: false, news: '구독 중' }))
