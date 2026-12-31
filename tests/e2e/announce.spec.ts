import type { Page } from '@playwright/test'
import { expect, expectAnnounced, test, useServer } from './fixtures'

// 화면 낭독기에 보내는 알림(#360, #361). 실제로 어떻게 들리는지는 NVDA로 따로 확인한다.

// 알림 영역과 화면 아래 안내(.toast)에 들어온 글과, 초점이 마지막으로 옮겨 간 뒤 지난 시간을 모은다
type Said = { text: string; sinceFocus: number }
const collect = (page: Page) => page.addInitScript(() => {
  const said: Said[] = []
  let focused = 0
  if (window.speechSynthesis) window.speechSynthesis.getVoices = () => [] // 소리 대신 알림 영역에 글로 나오게 한다(fixtures.ts)
  Object.assign(window, { said })
  document.addEventListener('focusin', () => { focused = performance.now() })
  new MutationObserver((records) => {
    for (const { target, addedNodes } of records) {
      if (!(target as Element).closest?.('[data-announce], .toast')) continue
      for (const node of addedNodes) said.push({ text: node.textContent ?? '', sinceFocus: performance.now() - focused })
    }
  }).observe(document, { childList: true, subtree: true })
})
const said = (page: Page) => page.evaluate(() => (window as unknown as { said: Said[] }).said)
const count = async (page: Page, text: string) => (await said(page)).filter((one) => one.text.includes(text)).length

test('시각 지원을 켜면 창의 설명으로 알리고, 고른 결과는 초점이 돌아간 뒤에 알린다', async ({ signedIn: page }) => {
  await collect(page)
  await page.goto('/')
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
  await page.keyboard.press('Tab')
  await page.keyboard.press('Enter')
  const start = page.getByRole('dialog', { name: '어떤 화면으로 시작할까요?' })
  await expect(start).toHaveAccessibleDescription(/^시각 지원을 켰습니다\./)
  await start.getByRole('button', { name: /홈으로 시작/ }).click()
  await expect.poll(() => count(page, '홈으로 시작합니다.')).toBe(1)
  const chosen = (await said(page)).find(({ text }) => text.includes('홈으로 시작합니다.'))!
  expect(chosen.sinceFocus).toBeGreaterThan(300)
  expect(await count(page, '시각 지원을 켰습니다.')).toBe(0) // 창이 이미 읽었다

  // 이미 고른 뒤에 끄고 다시 켜면 창이 없으므로 알림으로 알린다
  const toggle = page.getByRole('button', { name: /^시각 지원/, pressed: true })
  await toggle.click()
  await expectAnnounced(page, '시각 지원을 껐습니다.')
  await page.getByRole('button', { name: '시각 지원', exact: true }).click()
  await expectAnnounced(page, '시각 지원을 켰습니다.')
  await expect(start).toHaveCount(0)
})

const video = {
  video_id: 'v1', title: '김장 담그기', description: '', channel: { channel_id: 'c1', name: '부엌' }, category: '요리',
  duration_ms: 60_000, view_count: 1, like_count: 0, published_at: '2026-12-30T00:00:00Z', thumbnail_url: null, playback_url: null,
  tracks: { description: null, captions: null }, license_url: null, credit: null, tags: [],
}
test.describe('검색 결과 알림', () => {
  let items: object[]
  let broken: boolean
  test.beforeEach(async ({ page }) => {
    items = [video, { ...video, video_id: 'v2', title: '김장 김치 보관' }]
    broken = false
    await collect(page)
    await useServer(page, async (route) => {
      if (!new URL(route.request().url()).pathname.endsWith('/search')) return route.fulfill({ json: { items: [], next_page: null } })
      await new Promise((done) => setTimeout(done, 400)) // 제목에 초점이 간 뒤에 답이 온다
      return broken ? route.fulfill({ status: 500, json: {} }) : route.fulfill({ json: { items, next_page: null } })
    })
  })

  for (const visual of [false, true]) {
    test(`${visual ? '시각 지원' : '기본'} 화면에서 결과가 오면 개수를 한 번 알린다`, async ({ page }) => {
      if (visual) await page.addInitScript(() => localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home' })))
      await page.goto('/#/search?q=김장')
      await expect(page.locator('html')).toHaveAttribute('data-visual', visual ? 'on' : 'off')
      await expectAnnounced(page, '영상 2개를 찾았습니다.')

      items = []
      await page.goto('/#/search?q=없는말')
      await expectAnnounced(page, '검색 결과가 없습니다. 다른 말로 찾아 주세요.')
      expect(await count(page, '찾았습니다.')).toBe(1)

      // 실패는 role="alert"가 읽고, 다시 해서 결과가 오면 알린다
      broken = true
      await page.goto('/#/search?q=김치')
      await expect(page.getByRole('alert')).toBeVisible()
      broken = false
      items = [video]
      await page.getByRole('button', { name: '다시 시도' }).click()
      await expectAnnounced(page, '영상 1개를 찾았습니다.')
    })
  }

  test('시각 지원에서 말로 찾으면 목록과 함께 읽은 개수를 다시 알리지 않는다', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home' })))
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toBeAttached()
    await page.keyboard.press('Alt+KeyM')
    const words = page.getByRole('dialog', { name: '말하거나 입력하기' }).getByRole('textbox', { name: '할 말' })
    await words.fill('김장 영상 찾아 줘')
    await words.press('Enter')
    await expectAnnounced(page, '검색 결과 2개입니다.') // 시험 브라우저에는 한국어 목소리가 없어 알림으로 나온다
    expect(await count(page, '찾았습니다.')).toBe(0)
  })
})
