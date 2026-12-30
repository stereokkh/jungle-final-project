import { attachHls } from '../player/attachHls'

const WAIT = 20_000
type Draw = (source: CanvasImageSource, width: number, height: number) => void

export const canGrabWindow = 'getDisplayMedia' in (navigator.mediaDevices ?? {}) // 휴대폰에는 없다

// 방송 전에 게임 창에서 화면 한 장을 받아 그린다. 다 그리면 창은 더 보지 않는다. 고르지 않고 닫으면 NotAllowedError가 난다.
export async function grabWindow(draw: Draw) {
  const stream = await navigator.mediaDevices.getDisplayMedia({ video: { displaySurface: 'window' }, audio: false })
  const video = document.createElement('video')
  video.muted = true
  let timer = 0
  try {
    video.srcObject = stream
    await Promise.race([
      video.play(),
      new Promise((_, fail) => { timer = window.setTimeout(() => fail(new Error('창의 화면이 오지 않는다')), WAIT) }),
    ])
    draw(video, video.videoWidth, video.videoHeight)
  } finally {
    clearTimeout(timer)
    stream.getTracks().forEach((track) => track.stop())
    video.srcObject = null
  }
}

// 방송에서 화면 한 장을 받아 그린다. 다 그리면 방송은 더 받지 않는다.
export async function grabFrame(url: string, draw: Draw) {
  const video = document.createElement('video')
  video.muted = true
  video.playsInline = true
  const stop = new AbortController()
  let timer = 0
  try {
    await new Promise<void>((done, fail) => {
      timer = window.setTimeout(() => fail(new Error('방송 화면이 오지 않는다')), WAIT)
      video.addEventListener('timeupdate', () => { if (video.videoWidth && video.currentTime > 0) done() })
      attachHls(video, url)(stop.signal, () => fail(new Error('방송을 재생하지 못한다')), () => {}).then(() => video.play()).catch(fail)
    })
    draw(video, video.videoWidth, video.videoHeight)
  } finally {
    clearTimeout(timer)
    video.pause()
    stop.abort()
  }
}
