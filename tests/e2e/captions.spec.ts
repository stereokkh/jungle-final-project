import type { Page } from '@playwright/test'
import { expect, test, useServer } from './fixtures'

// 말하는 사람 옆 자막과 음악 막대, 그리고 #370 리뷰에서 찾은 두 가지. 영상이 숨거나 떠난 뒤에 화면이 멈추거나 소리가 다시 나지 않는지 본다.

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

// 자막의 답을 차례로 주고(마지막 것은 되풀이한다) 영상을 연다. 고른 설정은 새로 고쳐도 남는다
async function watch(page: Page, answers: object[], support: object = { captions: true }) {
  await useServer(page, async (route) => {
    const { pathname } = new URL(route.request().url())
    if (pathname.endsWith('/videos/v1/captions')) return route.fulfill({ json: { credit: '', version: 1, polishing: false, ...(answers.length > 1 ? answers.shift() : answers[0]) } })
    return route.fulfill({ json: pathname.endsWith('/videos/v1') ? VIDEO : { items: [], next_page: null } })
  })
  await page.addInitScript((support) => { if (!localStorage.getItem('audivia.support')) localStorage.setItem('audivia.support', JSON.stringify(support)) }, support)
  await page.goto('/#/watch/v1')
}
async function openSettings(page: Page) {
  await page.locator('section.player').hover()
  await page.getByRole('button', { name: '자막과 재생 설정' }).click()
}
const FACES = '대사를 말하는 사람 옆에'
const MUSIC = '음악 표시'

test('설정 첫 화면에서 대사를 말하는 사람 옆에 띄우고, 새로 고쳐도 이어진다', async ({ page }) => {
  await watch(page, [{ cues: [CUE] }])
  const beside = page.locator('.player .near-caption')
  await expect(page.locator('.player .caption-box')).toContainText('안녕하세요')
  await expect(beside).toHaveCount(0) // 처음에는 꺼져 있다
  await openSettings(page)
  const row = page.getByRole('switch', { name: FACES })
  await expect(row).toHaveAttribute('aria-checked', 'false')
  await row.press('Enter')
  await expect(row).toHaveAttribute('aria-checked', 'true')
  await expect(beside).toHaveText('안녕하세요')
  await page.reload()
  await expect(beside).toHaveText('안녕하세요')
  await openSettings(page)
  await row.click()
  await expect(beside).toHaveCount(0)
})

test('사람의 자리를 아직 찾는 중이면 까닭을 보이고, 다 찾으면 새로 고치지 않아도 켤 수 있다', async ({ page }) => {
  const { near, ...plain } = CUE
  await watch(page, [{ cues: [plain], polishing: true }, { cues: [CUE], version: 2 }], { captions: true, captionPlace: 'speaker' })
  await openSettings(page)
  await expect(page.getByRole('button', { name: FACES })).toHaveAttribute('aria-disabled', 'true')
  await expect(page.getByRole('button', { name: FACES })).toContainText('얼굴 찾는 중')
  await expect(page.locator('.player .caption-box')).toContainText('안녕하세요') // 그동안은 아래에 나온다
  await expect(page.getByRole('switch', { name: FACES })).toHaveAttribute('aria-checked', 'true', { timeout: 15_000 })
  await expect(page.locator('.player .near-caption')).toHaveText('안녕하세요')
})

test('사람의 자리가 없는 영상과 자막을 끈 때에는 켤 수 없고 까닭이 보인다', async ({ page }) => {
  const { near, ...plain } = CUE
  await watch(page, [{ cues: [plain] }], { captions: true, captionPlace: 'speaker' })
  await openSettings(page)
  const row = (name: string) => page.locator('.player-settings .settings-row', { hasText: name })
  await expect(row(FACES)).toContainText('얼굴 못 찾음')
  await row(FACES).click()
  await expect(row(FACES)).toContainText('얼굴 못 찾음')
  await expect(page.locator('.player .caption-box')).toContainText('안녕하세요')
  for (const [kind, faces, music] of [['대사만', '얼굴 못 찾음', '소리 자막 꺼짐'], ['소리만', '대사 꺼짐', null], ['끄기', '자막 꺼짐', '자막 꺼짐']] as const) {
    await page.locator('.player-settings [data-view="captions"]').click()
    await page.getByRole('radio', { name: kind, exact: true }).check()
    await page.locator('.settings-back').click()
    await expect(row(FACES)).toContainText(faces)
    if (music) await expect(row(MUSIC)).toContainText(music)
    else await expect(page.getByRole('switch', { name: MUSIC })).toHaveAttribute('aria-checked', 'true')
  }
})

test('설정 첫 화면에서 음악 표시를 끄면 자막 옵션의 음악도 꺼지고, 새로 고쳐도 이어진다', async ({ page }) => {
  const song = { ...CUE, id: 2, cueType: 'bgm', text: '[♬ 잔잔한 음악]', near: undefined, music: { endMs: 200_000, stepMs: 200, bars: '13579', corner: 'rt' } }
  await watch(page, [{ cues: [CUE, song] }])
  const bars = page.locator('.player .music')
  await expect(bars).toBeVisible()
  await openSettings(page)
  const row = page.getByRole('switch', { name: MUSIC })
  await row.press('Enter')
  await expect(row).toHaveAttribute('aria-checked', 'false')
  await expect(bars).toHaveCount(0)
  await expect(page.locator('.player .caption-box')).not.toContainText('음악') // 이름만 아래로 옮겨 나오지도 않는다
  await page.reload()
  await expect(page.locator('.player .caption-box')).toContainText('안녕하세요')
  await expect(bars).toHaveCount(0)
  await openSettings(page)
  await page.locator('.player-settings [data-view="style"]').click()
  await page.locator('.player-settings').getByRole('button', { name: '자막 옵션' }).click()
  const chip = page.getByRole('dialog').getByRole('button', { name: '음악', exact: true })
  await expect(chip).toHaveAttribute('aria-pressed', 'false')
  await chip.click()
  await expect(bars).toHaveCount(1)
  await page.keyboard.press('Escape')
  await openSettings(page)
  await expect(row).toHaveAttribute('aria-checked', 'true')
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
