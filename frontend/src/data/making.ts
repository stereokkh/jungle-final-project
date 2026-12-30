import { useSyncExternalStore } from 'react'
import { USE_SAMPLE } from './api'
import type { Video } from './types'

// 해설이나 자막이 없는 영상에서 [만들기]를 누르면 AI가 만들고, 저장해서 다음 사람은 바로 쓴다.
// 해설을 만드는 주소는 #76, 자막은 #77에서 정한다. 그전까지는 예시 영상에서만 만드는 흉내를 낸다.
export type TrackName = 'captions' | 'description'
type Status = Video['tracks'][TrackName]
export const CAN_MAKE = USE_SAMPLE
const SAMPLE_MS = 6000

const made = new Map<string, Status>()
const listeners = new Set<() => void>()
let version = 0
const keyOf = (video: Video, name: TrackName) => `${video.video_id}:${name}`

function set(key: string, status: Status) {
  made.set(key, status)
  version++
  for (const listener of listeners) listener()
}

// 화면을 떠나도 계속 만든다. 다 되면 onDone을 부른다.
export function makeTrack(video: Video, name: TrackName, onDone: () => void) {
  set(keyOf(video, name), 'processing')
  setTimeout(() => {
    set(keyOf(video, name), 'done')
    onDone()
  }, SAMPLE_MS)
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

// 보는 동안 만든 것을 반영한 영상 정보
export function useMadeTracks(video: Video): Video {
  useSyncExternalStore(subscribe, () => version)
  const status = (name: TrackName) => made.get(keyOf(video, name)) ?? video.tracks[name]
  return { ...video, tracks: { captions: status('captions'), description: status('description') } }
}

// 아직 완성되지 않은 자막과 해설을 어디까지 만들었는지 알리는 말(docs/ux-messages.md 3.3). "없다"고 하면 특정 영상에만 있는 기능으로 들린다.
// 실제 상태와 다르게 말하지 않도록 상태마다 나눈다. short는 설정 창의 짧은 말이다.
export function progressOf(name: TrackName, status: Status): { short: string; text: string } | null {
  const what = name === 'captions' ? '자막' : '해설'
  const later = `완성되면 이 영상에서 ${name === 'captions' ? '볼' : '들을'} 수 있습니다.`
  switch (status) {
    case 'done': return null
    case 'processing': return { short: '만드는 중', text: `AI가 ${what}을 만들고 있습니다. ${later}` }
    case 'queued': return { short: '차례 기다리는 중', text: `AI가 ${what}을 만들 차례를 기다리고 있습니다. ${later}` }
    case 'failed': return { short: '만들지 못함', text: `AI가 ${what}을 만들지 못했습니다. 영상은 그대로 볼 수 있습니다.` }
    default: return { short: '만들기 전', text: `이 영상의 ${what}은 아직 만들기 전입니다.` }
  }
}
