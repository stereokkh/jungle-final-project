import type { Video } from '../../data/types'
import { session } from '../../data/session'
import { savedSupport } from '../../a11y/support'
import { createStore, createTabStore } from '../../shared/store'
import type { OwnedPlayer } from './createPlayer'
import { createFor } from './usePlayer'

// 소형 플레이어. 시청 화면의 플레이어를 그대로 넘겨받아서 다른 화면으로 가도 끊기지 않는다.
export type Held = { video: Video; player: OwnedPlayer; element: HTMLVideoElement | null }
export const mini = createStore<Held | null>(null)

export const watching = createStore<Video | null>(null) // 시청 화면에서 보고 있는 영상
export const nextWaiting = createStore(false) // 시각 지원에서 다음 영상을 재생하기 전에 기다리는 중인지. 그동안 다른 알림을 겹쳐 읽지 않는다
export const nowPlaying = createStore(false) // 시청이나 라이브 화면에서 재생하는 중인지. 알림을 모아 둘 때 쓴다

export function closeMini() {
  mini.get()?.player.destroy()
  mini.set(null)
}
// 소형 플레이어에서 새 영상을 열 때는 저장된 자막·해설 설정으로 시작한다. 시청 화면은 넘겨받은 플레이어의 값을 그대로 두므로(WatchPage) 여기서 넣어 둔다.
export function playInMini(video: Video) {
  closeMini()
  const made = createFor(video)
  const { captions, description } = savedSupport()
  made.player.setCaptions(captions)
  made.player.setDescription(description)
  mini.set({ video, ...made })
  void made.player.play()
}

// 이어서 볼 영상 목록. 카드의 [현재 재생목록에 추가]로 하나씩 넣거나, 재생목록의 [모두 재생]으로 한꺼번에 넣는다.
// 유튜브처럼 새로 고쳐도 남는다. 로그아웃하면 지운다.
export type Queue = { name: string; videos: Video[]; loop: boolean }
export const queue = createTabStore<Queue | null>('audivia.queue', null)
let signedIn = session.get() !== null
session.subscribe(() => {
  if (signedIn && !session.get()) queue.set(null)
  signedIn = session.get() !== null
})
export const CURRENT = '현재 재생목록'

export function addToQueue(video: Video, playing: Video | undefined) {
  const old = queue.get()
  const videos = old?.videos ?? (playing ? [playing] : [])
  queue.set({ name: CURRENT, loop: false, ...old, videos: [...videos.filter((item) => item.video_id !== video.video_id), video] })
}
export function removeFromQueue(id: string) {
  const { videos, ...rest } = queue.get()!
  const left = videos.filter((video) => video.video_id !== id)
  queue.set(left.length > 0 ? { ...rest, videos: left } : null)
}
export function shuffled(videos: Video[]) {
  return videos.map((video) => ({ video, at: Math.random() })).toSorted((a, b) => a.at - b.at).map(({ video }) => video)
}

// 목록에 있는 영상을 보고 있으면 그 앞뒤 영상
export function aroundInQueue({ videos, loop }: Queue, current: Video) {
  const at = videos.findIndex((video) => video.video_id === current.video_id)
  if (at < 0) return { at, next: undefined, previous: undefined }
  return { at, next: videos[at + 1] ?? (loop ? videos[0] : undefined), previous: videos[at - 1] }
}
