import { expect, expectPlaying, playedSeconds, test } from './fixtures'

// #83 이어보기: 다른 기기에서 보던 영상의 주소를 바로 열면 서버의 시청 기록이 영상 정보보다 늦게 온다.
// 예시 모드에는 서버의 기록이 없어서, 여기서만 서버 주소를 넣고 API의 답을 만든다. 실제 서버에는 요청하지 않는다.

const VIDEO = {
  video_id: 'v1', title: '이어서 볼 영상', description: '', channel: { name: '채널' }, category: '요리', duration_ms: 200_000,
  view_count: 0, published_at: '2026-12-01T00:00:00Z', tracks: { description: null, captions: null },
  thumbnail_url: null, playback_url: null, license_url: null, credit: null,
}

type Page = import('@playwright/test').Page

// 영상 주소를 바로 연다. 시청 기록은 answer를 부를 때까지 오지 않는다. saved에는 서버에 저장한 위치가 쌓인다.
async function open(page: Page, signedIn = true) {
  await page.route('**/src/data/api.ts*', async (route) => {
    const response = await route.fetch()
    const code = await response.text()
    expect(code).toContain('import.meta.env.VITE_API_URL')
    await route.fulfill({ response, body: code.replace('import.meta.env.VITE_API_URL', '""') }) // 화면과 같은 주소
  })
  const saved: number[] = []
  let answer = (_status: number, _position_ms?: number) => {}
  const history = new Promise<{ status: number; json: object }>((resolve) => {
    answer = (status, position_ms) => resolve({ status, json: { items: [{ video: VIDEO, position_ms, watched_at: '2026-12-28T00:00:00Z' }], next_page: null } })
  })
  await page.route('**/api/v1/**', async (route) => {
    const { pathname } = new URL(route.request().url())
    if (route.request().method() === 'POST' && pathname.endsWith('/history')) {
      saved.push(route.request().postDataJSON().position_ms)
      return route.fulfill({ json: {} })
    }
    if (pathname.endsWith('/history')) return route.fulfill(await history)
    if (pathname.endsWith('/videos/v1')) return route.fulfill({ json: VIDEO })
    return route.fulfill({ json: { items: [], next_page: null } })
  })
  if (signedIn) {
    await page.addInitScript(() => localStorage.setItem('audivia.session', JSON.stringify({ account: 'demo1', name: '체험 1', token: 'test' })))
  }
  await page.goto('/#/watch/v1')
  await expect(page.getByRole('heading', { level: 1, name: VIDEO.title })).toBeVisible()
  await page.locator('section.player').hover()
  return {
    saved,
    async answerHistory(status: number, position_ms?: number) {
      const done = page.waitForResponse((response) => response.url().includes('/history?'))
      answer(status, position_ms)
      await (await done).finished()
      await page.waitForTimeout(300) // 받은 기록이 화면에 반영될 시간
    },
  }
}
const press = (page: Page, name: '재생' | '일시정지') => page.getByRole('button', { name, exact: true }).click()

test('기록이 영상보다 늦게 와도 보던 곳부터 재생한다', async ({ page }) => {
  const { saved, answerHistory } = await open(page)
  expect(await playedSeconds(page)).toBe(0)
  await answerHistory(200, 95_000)
  expect(await playedSeconds(page)).toBe(95)

  await press(page, '재생')
  await expectPlaying(page)
  await press(page, '일시정지')
  await expect.poll(() => saved.length).toBeGreaterThan(0)
  expect(Math.min(...saved)).toBeGreaterThanOrEqual(95_000)
})

test('기록이 오기 전에 재생했으면 위치를 바꾸지 않고, 서버의 기록도 앞쪽 위치로 덮지 않는다', async ({ page }) => {
  const { saved, answerHistory } = await open(page)
  await press(page, '재생')
  await expectPlaying(page)
  await answerHistory(200, 95_000)
  await expectPlaying(page)
  expect(await playedSeconds(page)).toBeLessThan(30)
  await press(page, '일시정지')
  await page.waitForTimeout(300)
  expect(saved).toEqual([])

  // 전에 보던 곳을 지나면 다시 저장한다
  await page.keyboard.press('6') // 60%, 120초
  await press(page, '재생')
  await expectPlaying(page)
  await press(page, '일시정지')
  await expect.poll(() => saved.at(-1) ?? 0).toBeGreaterThanOrEqual(120_000)
})

test('기록이 오기 전에 다른 곳으로 옮겼으면 그대로 둔다', async ({ page }) => {
  const { answerHistory } = await open(page)
  await page.getByRole('button', { name: '재생', exact: true }).press('l') // 10초 앞으로
  await expect.poll(() => playedSeconds(page)).toBe(10)
  await answerHistory(200, 95_000)
  expect(await playedSeconds(page)).toBe(10)
})

test('기록을 받지 못해도 재생하고 위치를 저장한다', async ({ page }) => {
  const { saved, answerHistory } = await open(page)
  await press(page, '재생')
  await expectPlaying(page)
  await answerHistory(500)
  await press(page, '일시정지')
  await expect.poll(() => saved.length).toBeGreaterThan(0)
})

test('끝까지 본 영상은 처음부터 재생하고 위치를 저장한다', async ({ page }) => {
  const { saved, answerHistory } = await open(page)
  await press(page, '재생')
  await answerHistory(200, 199_000)
  await expectPlaying(page)
  expect(await playedSeconds(page)).toBeLessThan(30)
  await press(page, '일시정지')
  await expect.poll(() => saved.length).toBeGreaterThan(0)
})

test('로그인하지 않으면 처음부터 재생하고 위치를 저장하지 않는다', async ({ page }) => {
  const { saved } = await open(page, false)
  await press(page, '재생')
  await expectPlaying(page)
  await press(page, '일시정지')
  await page.waitForTimeout(300)
  expect(saved).toEqual([])
})
