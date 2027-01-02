import { useEffect, useSyncExternalStore } from 'react'
import { askCaptions, fetchCaptionJob, fetchVideo, USE_SAMPLE, type CaptionJob } from './api'
import type { Video } from './types'

// 해설이나 자막이 없는 영상에서 [만들기]를 누르면 AI가 만들고, 저장해서 다음 사람은 바로 쓴다.
// 자막은 서버에 요청한다(I4). 해설을 만드는 주소는 #76에서 정하고, 그전까지는 예시 영상에서만 만드는 흉내를 낸다.
export type TrackName = 'captions' | 'description'
type Status = Video['tracks'][TrackName]
const SAMPLE_MS = 6000
const CHECK_MS = 10_000 // 만드는 동안 다 됐는지 다시 묻는 간격

// 서버의 자막 프로그램이 맡는 영상인지는 서버가 알려 준다(backend/src/modules/sound/sources.py)
export const canMake = (video: Video, name: TrackName) =>
  USE_SAMPLE || (name === 'captions' && video.can_make_captions === true)
export const isMaking = (status: Status) => status === 'queued' || status === 'processing'

const made = new Map<string, Status>()
const jobs = new Map<string, CaptionJob>() // 기다리는 자막의 순번과 남은 시간
const listeners = new Set<() => void>()
let version = 0
const keyOf = (id: string, name: TrackName) => `${id}:${name}`

function changed() {
  version++
  for (const listener of listeners) listener()
}
function set(key: string, status: Status) {
  if (made.has(key) && made.get(key) === status) return
  made.set(key, status)
  changed()
}
function setJob(id: string, job: CaptionJob) {
  jobs.set(id, job)
  changed()
}

// 다 됐는지 지켜보는 영상과 지켜보는 곳의 수. 여러 곳에서 보아도 요청은 한 번만 보낸다.
const followed = new Map<string, number>()
const asked = new Map<string, (ok: boolean) => void>() // [만들기]를 누른 사람에게 알릴 것
let timer: ReturnType<typeof setInterval> | undefined

async function check(id: string) {
  const video = await fetchVideo(id).catch(() => null) // 인터넷이 잠깐 끊겨도 다음에 다시 묻는다
  if (!video || !followed.has(id)) return
  if (isMaking(video.tracks.captions)) void fetchCaptionJob(id).then((job) => setJob(id, job), () => {}) // 순번은 못 받아도 된다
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
  let job: CaptionJob
  try {
    job = await askCaptions(id)
  } catch (error) {
    set(key, before)
    throw error
  }
  setJob(id, job)
  set(key, job.status)
  if (!isMaking(job.status)) return onDone(job.status === 'done') // 그 사이에 다른 사람이 이미 만들었다
  const stop = follow(id)
  asked.set(key, (ok) => { stop(); onDone(ok) })
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

// 기다리는 자막의 순번과 남은 시간. short는 버튼에, long은 안내에 쓴다. 모르는 것은 적지 않는다.
// 시간은 어림한 값이라 10분부터는 5분 단위로 올려 적는다.
export function waitOf(id: string) {
  const { ahead, minutes } = jobs.get(id) ?? {}
  const about = minutes && (minutes < 10 ? minutes : Math.ceil(minutes / 5) * 5)
  return {
    short: [ahead && `앞에 ${ahead}편`, about && `약 ${about}분`].filter(Boolean).join(' · '),
    long: [ahead && ` 앞에 ${ahead}편이 있습니다.`, about && ` 약 ${about}분 걸립니다.`].filter(Boolean).join(''),
  }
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
