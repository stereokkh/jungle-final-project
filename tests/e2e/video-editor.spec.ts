import type { Page } from '@playwright/test'
import { expect, expectAnnounced, test, useServer } from './fixtures'

// 방송이 끝나면 뜨는 창과 동영상 편집기. 서버와 CDN의 답은 가짜로 만든다.

const LIVE = 'l_1a2b'
const MEDIA = 'https://media.test/hls'
const PLAYLIST = ['#EXTM3U', '#EXT-X-TARGETDURATION:2', '#EXTINF:2.000,', '000007.ts', '#EXT-X-GAP', '#EXTINF:2.000,', '000008.ts', '#EXTINF:1.500,', '000009.ts', '#EXTINF:30.0,', '000010.ts', '#EXT-X-ENDLIST', ''].join('\n')
const SAID = [
  { n: 7, offset: 0.5, duration: 1.2, text: '문이 열린다.' },
  { n: 9, offset: 0.5, duration: 2, text: '고양이가 들어온다.' },
  { n: 3, offset: 0, duration: 1, text: '다시보기에 없는 조각의 해설' },
]

async function open(page: Page, { ready = true, described = true, replay = true } = {}) {
  const now = { state: 'on', ready, said: SAID }
  await page.addInitScript(() => {
    localStorage.setItem('audivia.session', JSON.stringify({ account: 'u1', name: '방송인', token: 't' }))
    window.speechSynthesis.getVoices = () => []
  })
  await useServer(page, async (route) => {
    const { pathname } = new URL(route.request().url())
    if (pathname.endsWith('/studio/live')) {
      return route.fulfill({ json: {
        title: '함께 김장', description: '', category: '요리', save_replay: replay, detection: null, server_url: 'rtmp://localhost/live', stream_key: 'k', state: now.state,
        live: now.state === 'on' ? { live_id: LIVE, title: '함께 김장', viewer_count: 3, started_at: '2027-01-02T00:00:00Z', playback_url: `${MEDIA}/live/${LIVE}/index.m3u8` } : null,
      } })
    }
    if (pathname.endsWith('/videos/v_1a2b') && now.ready) {
      return route.fulfill({ json: { video_id: 'v_1a2b', title: '함께 김장', duration_ms: 35_500, tracks: { description: null, captions: null }, thumbnail_url: null, channel: { id: 7, name: '김장 채널' }, playback_url: `${MEDIA}/v_1a2b/index.m3u8` } })
    }
    await route.fulfill({ status: 404, json: { error: { code: 'video_not_found' } } })
  })
  const headers = { 'Access-Control-Allow-Origin': '*' }
  await page.route(`${MEDIA}/**`, (route) => {
    const { pathname } = new URL(route.request().url())
    if (pathname === `/hls/live/${LIVE}/ad.json` && described) return route.fulfill({ headers, json: { lines: now.said } })
    if (pathname === '/hls/v_1a2b/index.m3u8') return route.fulfill({ headers, contentType: 'application/vnd.apple.mpegurl', body: PLAYLIST })
    return route.fulfill({ status: 403, headers })
  })
  return now
}
const done = (page: Page) => page.goto('/#/studio/videos/v_1a2b/edit')
const cards = (page: Page) => page.locator('.st-editor-list > li')

test('방송이 끝나면 같은 화면에 완료 창이 뜨고, 거기서 편집기로 간다', async ({ page }) => {
  await page.clock.install()
  const now = await open(page, { ready: false })
  await page.goto('/#/studio/live')
  await expect(page.getByText('방송 중', { exact: true })).toBeVisible()
  await page.getByLabel('제목').fill('쓰던 제목')
  now.state = 'off'
  await page.clock.runFor(6_000)
  const dialog = page.getByRole('dialog', { name: '스트림 완료' })
  await expect(dialog).toContainText('함께 김장')
  await expect(dialog).toContainText('3명')
  await page.keyboard.press('Space') // 치던 키에 창이 닫히지 않는다
  await expect(dialog).toBeVisible()
  await expect(page).toHaveURL(/#\/studio\/live$/)
  // 닫아도 쓰던 글이 남고, 편집기로 가는 길이 남는다
  await dialog.getByRole('button', { name: '닫기' }).click()
  await expect(page.getByLabel('제목')).toHaveValue('쓰던 제목')
  await expect(page.getByRole('link', { name: '끝난 방송 수정하기' })).toBeVisible()
  await page.reload() // 새로 고쳐도 남는다
  await expect(page.getByRole('link', { name: '끝난 방송 수정하기' })).toBeVisible()

  now.state = 'on'
  await page.clock.runFor(6_000)
  await expect(page.getByText('방송 중', { exact: true })).toBeVisible()
  now.state = 'off'
  await page.clock.runFor(6_000)
  await dialog.getByRole('button', { name: '스튜디오에서 수정' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '동영상 편집기' })).toBeFocused()
  await expect(page.getByText('라이브 스트림을 처리하고 있습니다.')).toBeVisible()
  now.ready = true
  await page.clock.runFor(11_000)
  await expect(page.getByRole('heading', { level: 2, name: '확인할 나레이션 2개' })).toBeVisible()
  await expect(cards(page).nth(0)).toContainText('0:00.5')
  await expect(cards(page).nth(1)).toContainText('0:04.5') // 빠진 조각의 길이도 센다
})

test('다시보기를 남기지 않는 방송은 완료 창에 수정 버튼이 없다', async ({ page }) => {
  await page.clock.install()
  const now = await open(page, { replay: false })
  await page.goto('/#/studio/live')
  await expect(page.getByText('방송 중', { exact: true })).toBeVisible()
  now.state = 'off'
  await page.clock.runFor(6_000)
  const dialog = page.getByRole('dialog', { name: '스트림 완료' })
  await expect(dialog).toContainText('수정할 영상이 없습니다')
  await expect(dialog.getByRole('button', { name: '스튜디오에서 수정' })).toHaveCount(0)
})

test('타임라인에서 나레이션을 끌어 옮기고, 실행취소하고, 확대한다', async ({ page }) => {
  await open(page)
  await done(page)
  const line = page.locator('.st-timeline-row .line').filter({ hasText: '고양이가' })
  const drag = async (by: number) => {
    await line.scrollIntoViewIfNeeded()
    const box = (await line.boundingBox())!
    await page.mouse.move(box.x + 5, box.y + 5)
    await page.mouse.down()
    await page.mouse.move(box.x + 5 + by, box.y + 5, { steps: 4 })
    await page.mouse.up()
  }
  await drag(200)
  await expect(cards(page).nth(1)).toContainText('고침')
  await expect(cards(page).nth(1)).not.toContainText('0:04.5')
  await page.getByRole('button', { name: '실행취소' }).click()
  await expect(cards(page).nth(1)).toContainText('0:04.5')
  await page.getByRole('button', { name: '재실행' }).click()
  await expect(cards(page).nth(1)).not.toContainText('0:04.5')
  await page.getByRole('button', { name: '실행취소' }).click()
  await drag(-110) // 앞의 나레이션과 겹치면 옮기지 않는다
  await expectAnnounced(page, '겹쳐서 옮기지 않았습니다.')
  await expect(cards(page).nth(1)).toContainText('0:04.5')
  const before = (await line.boundingBox())!.width
  await page.getByRole('button', { name: '확대' }).click()
  expect((await line.boundingBox())!.width).toBeGreaterThan(before * 1.8)
})

test('나레이션을 고치고, 빼고, 더한 것이 새로 고쳐도 남는다', async ({ page }) => {
  await open(page)
  await done(page)
  await cards(page).nth(0).getByRole('button', { name: '고치기' }).focus()
  await page.keyboard.press('Enter')
  const text = page.getByLabel('나레이션', { exact: true })
  const save = page.getByRole('button', { name: '저장', exact: true })
  await expect(text).toBeFocused()
  await text.fill('문이 아주 천천히 열리고 고양이 한 마리가 문틈으로 고개를 내민다.')
  await expectAnnounced(page, '0:04.5 나레이션과 겹칩니다.')
  await expect(text).toHaveAttribute('aria-invalid', 'true')
  await save.click()
  await expect(text).toBeFocused()
  await text.fill('문이 천천히 열린다.')
  await save.click()
  await expect(cards(page).nth(0).getByRole('button', { name: /0:00.5/ })).toBeFocused()

  await cards(page).nth(1).getByRole('button').first().click()
  await page.getByRole('button', { name: '빼기' }).click()
  await page.getByRole('button', { name: '나레이션 추가' }).click()
  for (let i = 0; i < 20; i++) await page.getByRole('button', { name: '0.5초 늦게' }).click()
  await text.fill('고양이가 눕는다.')
  await save.click()

  for (const again of [false, true]) {
    if (again) await page.reload()
    await expect(page.getByRole('heading', { level: 2, name: /나레이션을 모두 확인했습니다/ })).toContainText('뺀 나레이션 1개')
    await expect(cards(page)).toHaveCount(3)
    await expect(cards(page).filter({ hasText: '문이 천천히 열린다.' })).toContainText('고침')
    await expect(cards(page).filter({ hasText: '고양이가 눕는다.' })).toContainText('직접 더함')
    await expect(cards(page).filter({ hasText: '고양이가 들어온다.' })).toContainText('뺌')
  }
})

test('쓰던 글이 있으면 다른 줄로 넘어가지 않고, 바꾼 것이 없으면 넘어간다', async ({ page }) => {
  await open(page)
  await done(page)
  const text = page.getByLabel('나레이션', { exact: true })
  await cards(page).nth(0).getByRole('button', { name: '고치기' }).click()
  await text.fill('쓰던 글')
  await cards(page).nth(1).getByRole('button').first().click()
  await expectAnnounced(page, '고치던 나레이션을 먼저 저장하거나 취소해 주세요.')
  await expect(text).toHaveValue('쓰던 글')
  await expect(text).toBeFocused()
  await text.fill('문이 열린다.')
  await cards(page).nth(1).getByRole('button').first().click()
  await expect(text).toHaveCount(0)
  await expect(cards(page).nth(1).getByRole('button', { name: '고치기' })).toBeVisible()
})

test('뺀 자리에 다른 나레이션을 넣었으면 다시 넣지 않고 알린다', async ({ page }) => {
  await open(page)
  await done(page)
  await cards(page).nth(1).getByRole('button').first().click()
  await page.getByRole('button', { name: '빼기' }).click()
  await page.getByRole('button', { name: '나레이션 추가' }).click()
  await page.getByLabel('나레이션', { exact: true }).fill('새 글')
  await page.getByRole('button', { name: '저장', exact: true }).click()
  await cards(page).filter({ hasText: '고양이가 들어온다.' }).getByRole('button').first().click()
  await page.getByRole('button', { name: '다시 넣기' }).click()
  await expectAnnounced(page, '겹쳐서 다시 넣지 못했습니다.')
  await expect(cards(page).filter({ hasText: '고양이가 들어온다.' })).toContainText('뺌')
})

test('나레이션 없이 끝난 방송에도 나레이션을 더할 수 있다', async ({ page }) => {
  await open(page, { described: false })
  await done(page)
  await expect(page.getByRole('heading', { level: 2, name: '나레이션이 없습니다' })).toBeVisible()
  await expect(page.getByRole('button', { name: '나레이션 추가' })).toBeEnabled()
})

test('나레이션이 많으면 목록 안에서만 스크롤되고, 타임라인에서 고른 줄이 보인다', async ({ page }) => {
  const now = await open(page)
  now.said = Array.from({ length: 30 }, (_, i) => ({ n: 10, offset: i, duration: 0.5, text: `나레이션 ${i + 1}번` }))
  await done(page)
  await expect(cards(page)).toHaveCount(30)
  expect(await page.locator('.st-editor-list').evaluate((list) => list.scrollHeight > list.clientHeight && list.clientHeight < 500)).toBe(true)
  await expect(cards(page).nth(24)).not.toBeInViewport()
  await page.locator('.st-timeline-row .line').nth(24).click()
  await expect(cards(page).nth(24)).toBeInViewport({ ratio: 0.95 })
})

test('영상과 나레이션 칸의 위아래 끝이 맞고, 페이지가 괜히 길어지지 않는다', async ({ page }) => {
  const now = await open(page)
  now.said = Array.from({ length: 30 }, (_, i) => ({ n: 10, offset: i, duration: 0.5, text: `나레이션 ${i + 1}번` }))
  await done(page)
  await expect(cards(page)).toHaveCount(30)
  for (const width of [1920, 1440, 1100, 960]) {
    await page.setViewportSize({ width, height: 900 })
    const left = (await page.getByLabel('편집하는 영상').boundingBox())!
    const right = (await page.locator('.st-editor-inner').boundingBox())!
    expect(Math.abs(left.y - right.y)).toBeLessThan(1)
    expect(Math.abs(left.height - right.height)).toBeLessThan(1)
    const extra = await page.evaluate(() => document.documentElement.scrollHeight - Math.max(innerHeight, document.querySelector('.st-timeline')!.getBoundingClientRect().bottom + scrollY))
    expect(extra).toBeLessThan(120)
  }
})

test('편집기에서는 왼쪽이 내 채널과 그 영상의 메뉴로 바뀌고, 나가면 돌아온다', async ({ page }) => {
  await open(page)
  await done(page)
  const menu = page.getByRole('navigation', { name: '동영상 메뉴' })
  await expect(menu).toContainText('김장 채널')
  await expect(menu).toContainText('함께 김장')
  await expect(menu.getByRole('link', { name: '편집기' })).toHaveAttribute('aria-current', 'page')
  await expect(menu.getByRole('link', { name: '다시보기 열기' })).toHaveAttribute('href', /watch\/v_1a2b/)
  await menu.getByRole('link', { name: '동영상 목록으로' }).click()
  await expect(page.getByRole('navigation', { name: '스튜디오 메뉴' })).toBeVisible()
})

test('들어 보던 중에 화면을 떠나면 나레이션이 나오지 않는다', async ({ page }) => {
  await open(page)
  await done(page)
  await page.evaluate(() => {
    const spoken: string[] = []
    Object.assign(window, { spoken })
    window.speechSynthesis.speak = (said) => { spoken.push(said.text) }
    HTMLMediaElement.prototype.play = () => new Promise(() => {}) // 영상이 나오지 않는 상태
  })
  await page.getByRole('button', { name: '들어 보기' }).click()
  await page.getByRole('link', { name: '동영상 목록으로' }).click()
  await page.waitForTimeout(5500) // 영상이 안 나오면 5초 뒤에 읽기 시작한다
  expect(await page.evaluate(() => (window as unknown as { spoken: string[] }).spoken)).toEqual([])
})

test('시작 시각을 직접 적거나 영상 위치로 맞춘다', async ({ page }) => {
  await open(page)
  await done(page)
  await page.getByRole('button', { name: '나레이션 추가' }).click()
  const start = page.getByLabel('시작 시각', { exact: true }).and(page.locator('input'))
  const text = page.getByLabel('나레이션', { exact: true })
  await text.fill('고양이가 눕는다.')
  for (const [typed, message] of [['아무거나', '시작 시각을 30:00처럼 적어 주세요.'], ['99:00', '영상이 0:35.5에 끝납니다.']]) {
    await start.fill(typed)
    await page.getByRole('button', { name: '저장', exact: true }).click()
    await expect(start).toBeFocused()
    await expect(start).toHaveAttribute('aria-invalid', 'true')
    await expect(page.getByText(message).first()).toBeVisible()
  }
  await start.fill('20.5')
  await text.focus()
  await expect(start).toHaveValue('0:20.5')
  await page.getByLabel('편집하는 영상').evaluate((video) => Object.defineProperty(video, 'currentTime', { value: 32.3, writable: true }))
  await page.getByRole('button', { name: '영상 위치로 맞추기' }).click()
  await expect(start).toHaveValue('0:32.3')
  await page.getByRole('button', { name: '저장', exact: true }).click()
  await expect(cards(page).filter({ hasText: '고양이가 눕는다.' })).toContainText('0:32.3')
})
