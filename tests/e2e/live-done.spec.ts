import type { Page } from '@playwright/test'
import { expect, expectAnnounced, test, useServer } from './fixtures'

// 방송이 끝난 뒤의 화면. 서버와 CDN의 답은 가짜로 만든다.

const LIVE = 'l_1a2b'
const MEDIA = 'https://media.test/hls'
const PLAYLIST = ['#EXTM3U', '#EXT-X-TARGETDURATION:2', '#EXTINF:2.000,', '000007.ts', '#EXT-X-GAP', '#EXTINF:2.000,', '000008.ts', '#EXTINF:1.500,', '000009.ts', '#EXTINF:30.0,', '000010.ts', '#EXT-X-ENDLIST', ''].join('\n')
const SAID = [
  { n: 7, offset: 0.5, duration: 1.2, text: '문이 열린다.' },
  { n: 9, offset: 0.5, duration: 2, text: '고양이가 들어온다.' },
  { n: 3, offset: 0, duration: 1, text: '다시보기에 없는 조각의 해설' },
]

async function open(page: Page, { ready = true, described = true } = {}) {
  const now = { state: 'on', ready }
  await page.addInitScript(() => {
    localStorage.setItem('audivia.session', JSON.stringify({ account: 'u1', name: '방송인', token: 't' }))
    window.speechSynthesis.getVoices = () => []
  })
  await useServer(page, async (route) => {
    const { pathname } = new URL(route.request().url())
    if (pathname.endsWith('/studio/live')) {
      return route.fulfill({ json: {
        title: '함께 김장', description: '', category: '요리', save_replay: true, detection: null, server_url: 'rtmp://localhost/live', stream_key: 'k', state: now.state,
        live: now.state === 'on' ? { live_id: LIVE, title: '함께 김장', viewer_count: 3, playback_url: `${MEDIA}/live/${LIVE}/index.m3u8` } : null,
      } })
    }
    if (pathname.endsWith('/videos/v_1a2b') && now.ready) {
      return route.fulfill({ json: { video_id: 'v_1a2b', title: '함께 김장', duration_ms: 35_500, tracks: { description: null, captions: null }, thumbnail_url: null, playback_url: `${MEDIA}/v_1a2b/index.m3u8` } })
    }
    await route.fulfill({ status: 404, json: { error: { code: 'video_not_found' } } })
  })
  const headers = { 'Access-Control-Allow-Origin': '*' }
  await page.route(`${MEDIA}/**`, (route) => {
    const { pathname } = new URL(route.request().url())
    if (pathname === `/hls/live/${LIVE}/ad.json` && described) return route.fulfill({ headers, json: { lines: SAID } })
    if (pathname === '/hls/v_1a2b/index.m3u8') return route.fulfill({ headers, contentType: 'application/vnd.apple.mpegurl', body: PLAYLIST })
    return route.fulfill({ status: 403, headers })
  })
  return now
}
const done = (page: Page) => page.goto(`/#/studio/live/done/${LIVE}`)
const cards = (page: Page) => page.locator('.st-review-list > li')

test('방송이 끝나면 이 화면으로 오고, 다시보기가 되면 나간 해설이 나온다', async ({ page }) => {
  await page.clock.install()
  const now = await open(page, { ready: false })
  await page.goto('/#/studio/live')
  await expect(page.getByText('방송 중', { exact: true })).toBeVisible()
  now.state = 'off'
  await page.clock.runFor(6_000)
  await expect(page.getByRole('heading', { level: 1, name: '방송이 끝났습니다' })).toBeFocused()
  await expect(page.getByText('다시보기를 만들고 있습니다.')).toBeVisible()
  now.ready = true
  await page.clock.runFor(11_000)
  await expect(page.getByRole('heading', { level: 2, name: '확인할 장면 해설 2개' })).toBeVisible()
  await expect(cards(page).nth(0)).toContainText('0:00.5')
  await expect(cards(page).nth(1)).toContainText('0:04.5') // 빠진 조각의 길이도 센다
})

test('글을 쓰던 중에 방송이 끝나면 옮기지 않고 버튼만 보인다', async ({ page }) => {
  await page.clock.install()
  const now = await open(page)
  await page.goto('/#/studio/live')
  await page.getByLabel('제목').fill('쓰던 제목')
  now.state = 'off'
  await page.clock.runFor(6_000)
  const go = page.getByRole('link', { name: '끝난 방송의 해설 확인하기' })
  await expect(go).toBeVisible()
  await expect(page.getByLabel('제목')).toHaveValue('쓰던 제목')
  await go.click()
  await expect(page.getByRole('heading', { level: 1, name: '방송이 끝났습니다' })).toBeVisible()
})

test('해설을 고치고, 빼고, 더한 것이 새로 고쳐도 남는다', async ({ page }) => {
  await open(page)
  await done(page)
  await page.getByRole('button', { name: /^고치기.*0:00.5/ }).focus()
  await page.keyboard.press('Enter')
  const text = page.getByLabel('장면 해설', { exact: true })
  await expect(text).toBeFocused()
  await text.fill('문이 아주 천천히 열리고 고양이 한 마리가 문틈으로 고개를 내민다.')
  await expect(page.getByText('0:04.5 해설과 겹칩니다.')).toBeVisible()
  await page.getByRole('button', { name: '저장하고 확인' }).click()
  await expectAnnounced(page, '0:04.5 해설과 겹칩니다.')
  await text.fill('문이 천천히 열린다.')
  await page.getByRole('button', { name: '저장하고 확인' }).click()
  await expect(page.getByRole('button', { name: /^고치기.*0:00.5/ })).toBeFocused()

  await page.getByRole('button', { name: /^빼기.*0:04.5/ }).click()
  await page.getByLabel('화면이나 소리가 잘못된 장면').check()
  await page.getByRole('button', { name: '지금 위치에 해설 추가' }).click()
  for (let i = 0; i < 20; i++) await page.getByRole('button', { name: '0.5초 뒤로' }).click()
  await text.fill('고양이가 눕는다.')
  await page.getByRole('button', { name: '저장하고 확인' }).click()

  for (const again of [false, true]) {
    if (again) await page.reload()
    await expect(page.getByRole('heading', { level: 2, name: /장면 해설을 모두 확인했습니다/ })).toContainText('뺀 해설 1개')
    await expect(cards(page)).toHaveCount(3)
    await expect(cards(page).filter({ hasText: '문이 천천히 열린다.' })).toContainText('고침')
    await expect(cards(page).filter({ hasText: '고양이가 눕는다.' })).toContainText('직접 더함')
    await expect(page.getByLabel('화면이나 소리가 잘못된 장면')).toBeChecked()
  }
})

test('해설 없이 끝난 방송에도 해설을 더할 수 있다', async ({ page }) => {
  await open(page, { described: false })
  await done(page)
  await expect(page.getByRole('heading', { level: 2, name: '방송에 나간 장면 해설이 없습니다' })).toBeVisible()
  await expect(page.getByRole('button', { name: '지금 위치에 해설 추가' })).toBeEnabled()
})
