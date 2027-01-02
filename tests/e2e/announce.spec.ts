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

  test('시각 지원에서 말로 찾으면 개수와 앞의 세 개를 알리고, 목소리는 [이 목록 듣기]를 눌러야 나온다', async ({ page }) => {
    items = [1, 2, 3, 4].map((id) => ({ ...video, video_id: `v${id}`, title: `김장 ${id}편` }))
    await page.addInitScript(() => {
      localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home' }))
      // 한국어 목소리가 있는 컴퓨터처럼 꾸미고, 소리 내어 읽은 글을 적어 둔다
      const spoken: string[] = []
      Object.assign(window, { spoken, SpeechSynthesisUtterance: class { constructor(readonly text: string) {} } })
      Object.assign(window.speechSynthesis, { getVoices: () => [{ lang: 'ko-KR' }], speak: ({ text }: { text: string }) => spoken.push(text), cancel: () => {} })
    })
    const spoken = () => page.evaluate(() => (window as unknown as { spoken: string[] }).spoken)
    const ask = async (words: string) => {
      await page.keyboard.press('Alt+KeyM')
      const input = page.getByRole('dialog', { name: '말하거나 입력하기' }).getByRole('textbox', { name: '할 말' })
      await input.fill(words)
      await input.press('Enter')
    }
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toBeAttached()
    await ask('김장 영상 찾아 줘')
    await expectAnnounced(page, '영상 4개를 찾았습니다. 1번. 김장 1편. 2번. 김장 2편. 3번. 김장 3편.')
    await page.waitForTimeout(700)
    expect(await count(page, '찾았습니다.')).toBe(1)
    expect(await spoken()).toEqual([])

    await page.getByRole('button', { name: '이 목록 듣기' }).press('Enter')
    await expect.poll(spoken).toEqual([expect.stringContaining('김장 검색 결과 4개입니다.')])

    // 실패도 목소리로 겹쳐 읽지 않는다. role="alert"가 한 번 읽는다
    broken = true
    await ask('김치 영상 찾아 줘')
    await expect(page.getByRole('alert')).toBeVisible()
    expect(await spoken()).toHaveLength(1)
  })
})
