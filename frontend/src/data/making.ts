import { useEffect, useSyncExternalStore } from 'react'
import { askCaptions, fetchVideo, USE_SAMPLE } from './api'
import type { Video } from './types'

// 해설이나 자막이 없는 영상에서 [만들기]를 누르면 AI가 만들고, 저장해서 다음 사람은 바로 쓴다.
// 자막은 서버에 요청한다(I4). 해설을 만드는 주소는 #76에서 정하고, 그전까지는 예시 영상에서만 만드는 흉내를 낸다.
export type TrackName = 'captions' | 'description'
type Status = Video['tracks'][TrackName]
const SAMPLE_MS = 6000
const CHECK_MS = 10_000 // 만드는 동안 다 됐는지 다시 묻는 간격

// 서버의 자막 프로그램은 소리가 있는, 모아 온 영상만 맡는다
export const canMake = (video: Video, name: TrackName) =>
  USE_SAMPLE || (name === 'captions' && video.origin === 'collected' && video.has_audio === true)
export const isMaking = (status: Status) => status === 'queued' || status === 'processing'

const made = new Map<string, Status>()
const listeners = new Set<() => void>()
let version = 0
const keyOf = (id: string, name: TrackName) => `${id}:${name}`

function set(key: string, status: Status) {
  if (made.has(key) && made.get(key) === status) return
  made.set(key, status)
  version++
  for (const listener of listeners) listener()
}

// 다 됐는지 지켜보는 영상과 지켜보는 곳의 수. 여러 곳에서 보아도 요청은 한 번만 보낸다.
const followed = new Map<string, number>()
const asked = new Map<string, (ok: boolean) => void>() // [만들기]를 누른 사람에게 알릴 것
let timer: ReturnType<typeof setInterval> | undefined

async function check(id: string) {
  const video = await fetchVideo(id).catch(() => null) // 인터넷이 잠깐 끊겨도 다음에 다시 묻는다
  if (!video || !followed.has(id)) return
  for (const name of ['captions', 'description'] as const) {
    const key = keyOf(id, name)
    const status = video.tracks[name]
    set(key, status)
    if (isMaking(status)) continue
    const tell = asked.get(key)
    asked.delete(key)
    tell?.(status === 'done')
  }
}

function follow(id: string) {
  followed.set(id, (followed.get(id) ?? 0) + 1)
  timer ??= setInterval(() => { for (const one of followed.keys()) void check(one) }, CHECK_MS)
  return () => {
    const left = followed.get(id)! - 1
    if (left) followed.set(id, left)
    else followed.delete(id)
    if (followed.size) return
    clearInterval(timer)
    timer = undefined
  }
}

// 화면을 떠나도 계속 만든다. 끝나면 onDone에 다 만들었는지를 알려 준다. 요청이 받아들여지지 않으면 오류를 던진다.
export async function makeTrack(video: Video, name: TrackName, onDone: (ok: boolean) => void) {
  const id = video.video_id
  const key = keyOf(id, name)
  const before = video.tracks[name]
  set(key, 'queued') // 답이 오기 전에 또 누르지 않게 한다
  if (USE_SAMPLE) {
    setTimeout(() => { set(key, 'done'); onDone(true) }, SAMPLE_MS)
    return
  }
  let status: Status
  try {
    status = await askCaptions(id)
  } catch (error) {
    set(key, before)
    throw error
  }
  set(key, status)
  if (!isMaking(status)) return onDone(status === 'done') // 그 사이에 다른 사람이 이미 만들었다
  const stop = follow(id)
  asked.set(key, (ok) => { stop(); onDone(ok) })
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

// 보는 동안 만든 것을 반영한 영상 정보. 만드는 중이면 다 될 때까지 다시 물어서, 새로 고치지 않아도 나온다.
export function useMadeTracks(video: Video): Video {
  useSyncExternalStore(subscribe, () => version)
  const id = video.video_id
  const status = (name: TrackName) => made.has(keyOf(id, name)) ? made.get(keyOf(id, name))! : video.tracks[name]
  const tracks = { captions: status('captions'), description: status('description') }
  const making = !USE_SAMPLE && (isMaking(tracks.captions) || isMaking(tracks.description))
  useEffect(() => {
    if (!making) return
    const stop = follow(id)
    void check(id) // 영상 목록은 처음에 한 번만 받아서 이미 다 됐을 수 있다
    return stop
  }, [id, making])
  return { ...video, tracks }
}
