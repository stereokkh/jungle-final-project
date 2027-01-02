import { expect, test, useServer } from './fixtures'

// #370 리뷰에서 찾은 두 가지. 영상이 숨거나 떠난 뒤에 화면이 멈추거나 소리가 다시 나지 않는지 본다.

const VIDEO = {
  video_id: 'v1', title: '말하는 사람 옆 자막', description: '', channel: { name: '채널' }, category: '요리', duration_ms: 200_000,
  view_count: 0, published_at: '2026-12-01T00:00:00Z', tracks: { description: null, captions: 'done' },
  thumbnail_url: null, playback_url: '/none.m3u8', license_url: null, credit: null,
}
const CUE = { id: 1, version: 1, startMs: 0, endMs: 200_000, layer: 0, cueType: 'dialogue', speaker: null, text: '안녕하세요', style: 'default', near: { x: 0.25, y: 0.3, faces: [[0.2, 0.2, 0.3, 0.4]] } }

test('플레이어가 숨었다가 다시 보여도 화면이 멈추지 않고, 자막은 말하는 사람 옆에 그대로 있다', async ({ page }) => {
  await useServer(page, async (route) => {
    const { pathname } = new URL(route.request().url())
    if (pathname.endsWith('/videos/v1/captions')) return route.fulfill({ json: { cues: [CUE], credit: '', version: 1, polishing: false } })
    return route.fulfill({ json: pathname.endsWith('/videos/v1') ? VIDEO : { items: [], next_page: null } })
  })
  await page.addInitScript(() => localStorage.setItem('audivia.support', JSON.stringify({ captions: true, captionPlace: 'speaker' })))
  await page.goto('/#/watch/v1')
  const line = page.locator('.player .near-caption')
  await expect(line).toHaveText('안녕하세요')
  const before = await line.boundingBox()

  const show = (on: boolean) => page.evaluate((on) => {
    document.querySelector<HTMLElement>('section.player')!.style.display = on ? '' : 'none'
    return new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))) // 크기가 바뀐 것을 화면이 알아챌 때까지
  }, on)
  await show(false)
  await expect(line).toBeHidden()
  await show(true)
  await expect(line).toBeVisible()
  expect(await line.boundingBox()).toEqual(before)
})

test('자막 자리 찾기: 그림의 크기가 0이거나 얼굴도 자리도 모르면 바로 끝난다', async ({ page }) => {
  await page.goto('/')
  const spots = await page.evaluate(async () => {
    const { nearSpot } = await import('/src/features/sound/nearSpot.ts' as string)
    const near = { x: 0.25, y: 0.3, faces: [[0.2, 0.2, 0.3, 0.4]] }
    const at = (right: number, bottom: number, who: object = near) => nearSpot(who, 0, 0, { left: 0, top: 0, right, bottom }, bottom, [])
    return [at(0, 0), at(0, 720), at(1280, 0), at(1280, 720, { faces: [] }), at(1280, 720) !== null]
  })
  expect(spots).toEqual([null, null, null, null, true])
})

test('아이폰의 라이브: 떠나는 도중에 난 오류로 방송을 다시 틀지 않는다', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, 'vendor', { get: () => 'Apple Computer, Inc.' }))
  await page.goto('/')
  const left = await page.evaluate(async () => {
    const { attachHls } = await import('/src/features/player/attachHls.ts' as string)
    const code = await (await fetch('/src/features/player/attachHls.ts')).text()
    const { default: Hls } = await import(/import\("([^"]*hls[^"]*)"\)/.exec(code)![1]) // 화면이 쓰는 것과 같은 hls.js
    const video = document.createElement('video')
    let plays = 0
    video.play = async () => { plays += 1 }
    const load = Hls.prototype.loadSource
    Hls.prototype.loadSource = function (url: string) { // 오류가 정리하는 도중에 오게 한다
      this.once(Hls.Events.DESTROYING, () => this.emit(Hls.Events.ERROR, Hls.Events.ERROR, { type: Hls.ErrorTypes.NETWORK_ERROR, fatal: true }))
      return load.call(this, url)
    }
    const leave = new AbortController()
    await attachHls(video, '/none.m3u8', false, true)(leave.signal, () => {}, () => {})
    leave.abort()
    return { src: video.getAttribute('src'), plays }
  })
  expect(left).toEqual({ src: null, plays: 0 })
})
