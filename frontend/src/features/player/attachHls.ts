import type { LoadPolicy } from 'hls.js'
import type { Attach } from './types'

// 지금 나오는 조각. number는 파일 이름의 번호, startMs는 플레이어의 시각이다. 라이브 자막이 때를 맞추는 데 쓴다
export type Piece = { number: number; startMs: number }

let measured = 0 // 앞에서 본 영상을 받으며 잰 인터넷 속도(bps)

// preview면 가장 낮은 화질로 몇 초만 앞서 받는다. 카드 크기에서는 충분하고, 잠깐 보고 마는 영상의 전송량을 줄인다.
// HLS 주소(.m3u8)를 <video>에 붙인다. Safari는 주소를 바로 읽고, 나머지 브라우저는 hls.js를 쓴다(I5).
// live면 Safari도 hls.js를 쓴다. 바로 읽으면 지금 나오는 조각을 알 수 없어 라이브 자막이 뜨지 않았다. 아이폰은 iOS 17.1부터 되고, 그보다 낮거나 hls.js가 실패하면 바로 읽는다.
export const attachHls = (video: HTMLVideoElement, url: string, preview = false, live = false): Attach => async (signal, onError, onQualities) => {
  const apple = navigator.vendor.startsWith('Apple') // 아이폰의 크롬도 여기에 든다
  function readDirectly() {
    video.addEventListener('error', onError)
    video.src = url
    signal.addEventListener('abort', () => {
      video.removeEventListener('error', onError)
      video.removeAttribute('src')
      video.load()
    })
  }
  if (apple && !(live && ('ManagedMediaSource' in window || 'MediaSource' in window))) return readDirectly()

  // 영상을 볼 때만 받는다. 작은 판(hls.js/light)은 소리를 따로 담은 영상(해설용으로 줄인 소리)에서 소리가 나지 않는다.
  const { default: Hls } = await import('hls.js')
  if (signal.aborted) return // 받는 사이에 다른 화면으로 갔다
  if (!Hls.isSupported()) throw new Error('이 브라우저는 HLS를 재생하지 못한다')
  // 그냥 두면 늘 가장 낮은 화질로 시작한다. 앞에서 잰 속도나 브라우저가 아는 속도(Mbps)를 알려 줘서 맞는 화질로 시작하게 한다.
  const { connection } = navigator as Navigator & { connection?: { downlink?: number } } // 파이어폭스에는 없다
  const speed = measured || (connection?.downlink ?? 0) * 1e6
  // 절반만 믿는다. 5Mbps에서 다 믿으면 1080p를 고르다가 첫 화면이 4~5초 늦어졌다
  // liveDurationInfinity: Safari처럼 방송 중에는 길이를 무한으로 둔다. 끝난 방송인지 길이로 안다.
  // 방송은 잠깐 막혀도 30초쯤 다시 받아 본다. 그냥 두면 재생목록을 한두 번 못 받아도 재생이 끝나서 [다시 시도]를 눌러야 한다. 없는 방송(4xx)은 기다리지 않는다
  const again = { maxNumRetry: 15, retryDelayMs: 1000, maxRetryDelayMs: 2000, shouldRetry: (_: unknown, count: number, __: boolean, reply?: { code?: number }) => count < 15 && Math.floor((reply?.code ?? 0) / 100) !== 4 }
  const patient = (policy: LoadPolicy) => ({ default: { ...policy.default, errorRetry: again } })
  // 미리 받는 길이를 60초로 막는다. 그냥 두면 낮은 화질을 100초 넘게 받아 두어 오래 흐리다.
  const hls = new Hls(preview
    ? { maxBufferLength: 4, maxMaxBufferLength: 4, startLevel: 0 }
    : { maxMaxBufferLength: 60, liveDurationInfinity: true, ...(live && { playlistLoadPolicy: patient(Hls.DefaultConfig.playlistLoadPolicy), fragLoadPolicy: patient(Hls.DefaultConfig.fragLoadPolicy) }), ...(speed && { abrEwmaDefaultEstimate: speed / 2 }) })
  const heightOf = (level: number) => {
    const { width = 0, height = 0 } = hls.levels[level] ?? {} // 오류가 난 화질은 hls.js가 목록에서 뺀다
    return Math.min(width, height) // 세로 영상은 폭이 화질이다
  }
  let recent: number[] = [] // 마지막 조각 3개를 받은 속도(bps)
  let kept: { start: number; height: number }[] = [] // 받아 둔 조각
  hls.on(Hls.Events.FRAG_BUFFERED, (_, { frag, stats }) => {
    if (frag.type !== 'main') return
    // hls.js는 인터넷이 잠깐 막혔던 것을 오래 기억한다. 조각 3개가 모두 빨랐으면 그 속도로 다시 시작한다.
    recent = [...recent.slice(-2), (stats.loaded * 8000) / Math.max(1, stats.loading.end - stats.loading.start)]
    const slowest = Math.min(...recent)
    if (recent.length === 3 && slowest > hls.bandwidthEstimate * 1.2) hls.bandwidthEstimate = slowest
    measured = hls.bandwidthEstimate

    // 화질이 다시 올라가면, 아직 나오지 않은 흐린 조각을 버려서 새 화질로 다시 받게 한다. 곧 나올 4초는 멈추지 않게 남긴다.
    const { start } = frag
    const height = heightOf(frag.level)
    const blurry = kept.filter((old) => old.height < height && old.start > video.currentTime + 4 && old.start < start)
    kept = kept.filter((old) => old.start !== start)
    if (hls.autoLevelEnabled && blurry.length > 0) {
      const from = Math.min(...blurry.map((old) => old.start))
      kept = kept.filter((old) => old.start < from || old.start > start)
      hls.trigger(Hls.Events.BUFFER_FLUSHING, { startOffset: from, endOffset: start, type: 'video' })
    }
    kept.push({ start, height })
  })
  // 라이브 조각의 이름은 000123.ts이고, 해설을 섞은 것은 000123-ad.ts다. 번호는 같다(docs/interfaces/streaming.md)
  hls.on(Hls.Events.FRAG_CHANGED, (_, { frag }) => {
    const name = /(\d+)(?:-ad)?\.ts$/.exec(frag.relurl ?? '')
    if (name) video.dispatchEvent(new CustomEvent<Piece>('piece', { detail: { number: Number(name[1]), startMs: Math.round(frag.start * 1000) } }))
  })
  let recovered = false
  hls.on(Hls.Events.ERROR, (_, { fatal, type }) => {
    if (!fatal || signal.aborted) return // 작은 오류는 hls.js가 다시 시도한다. 떠난 뒤에 온 오류로 다시 틀지 않는다
    if (type === Hls.ErrorTypes.MEDIA_ERROR && !recovered) {
      recovered = true
      hls.recoverMediaError()
    } else if (apple) {
      hls.destroy()
      readDirectly()
      video.play().catch(() => {}) // 막히면 멈춘 채로 있고, 시청자가 다시 누르면 나온다
    } else {
      onError()
    }
  })
  hls.on(Hls.Events.MANIFEST_PARSED, () => {
    if (preview) hls.autoLevelCapping = 0
    const heights = hls.levels.map((_, level) => heightOf(level))
    const choices = [...new Set(heights)].sort((a, b) => b - a) // 1080p가 3Mbps와 8Mbps로 두 개인 영상이 있다. 메뉴에는 하나만 보인다
    if (choices.length < 2 || choices.includes(0)) return
    onQualities(choices, (height) => { hls.nextLevel = height === null ? -1 : heights.lastIndexOf(height) }) // 같은 화질이면 더 선명한 것
  })
  hls.loadSource(url)
  hls.attachMedia(video)
  signal.addEventListener('abort', () => hls.destroy())
}
