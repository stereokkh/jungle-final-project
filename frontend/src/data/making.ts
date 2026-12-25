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
