import type { Attach } from './types'

let measured = 0 // 앞에서 본 영상을 받으며 잰 인터넷 속도(bps)

// HLS 주소(.m3u8)를 <video>에 붙인다. Safari는 주소를 바로 읽고, 나머지 브라우저는 hls.js를 쓴다(I5).
export const attachHls = (video: HTMLVideoElement, url: string): Attach => async (signal, onError, onQualities) => {
  if (navigator.vendor.startsWith('Apple')) {
    video.addEventListener('error', onError)
    video.src = url
    signal.addEventListener('abort', () => {
      video.removeEventListener('error', onError)
      video.removeAttribute('src')
      video.load()
    })
    return
  }

  // 영상을 볼 때만 받는다. 작은 판(hls.js/light)은 소리를 따로 담은 영상(해설용으로 줄인 소리)에서 소리가 나지 않는다.
  const { default: Hls } = await import('hls.js')
  if (signal.aborted) return // 받는 사이에 다른 화면으로 갔다
  if (!Hls.isSupported()) throw new Error('이 브라우저는 HLS를 재생하지 못한다')
  // 그냥 두면 늘 가장 낮은 화질로 시작한다. 앞에서 잰 속도나 브라우저가 아는 속도(Mbps)를 알려 줘서 맞는 화질로 시작하게 한다.
  const { connection } = navigator as Navigator & { connection?: { downlink?: number } } // 파이어폭스에는 없다
  const speed = measured || (connection?.downlink ?? 0) * 1e6
  // 절반만 믿는다. 5Mbps에서 다 믿으면 1080p를 고르다가 첫 화면이 4~5초 늦어졌다
  const hls = new Hls(speed ? { abrEwmaDefaultEstimate: speed / 2 } : {})
  hls.on(Hls.Events.FRAG_BUFFERED, () => { measured = hls.bandwidthEstimate })
  let recovered = false
  hls.on(Hls.Events.ERROR, (_, { fatal, type }) => {
    if (!fatal) return // 작은 오류는 hls.js가 다시 시도한다
    if (type === Hls.ErrorTypes.MEDIA_ERROR && !recovered) {
      recovered = true
      hls.recoverMediaError()
    } else {
      onError()
    }
  })
  hls.on(Hls.Events.MANIFEST_PARSED, () => {
    const heights = hls.levels.map(({ width, height }) => Math.min(width, height)) // 세로 영상은 폭이 화질이다
    if (heights.length < 2 || heights.some((height) => !height)) return
    onQualities(heights.toSorted((a, b) => b - a), (height) => { hls.nextLevel = height === null ? -1 : heights.indexOf(height) })
  })
  hls.loadSource(url)
  hls.attachMedia(video)
  signal.addEventListener('abort', () => hls.destroy())
}
