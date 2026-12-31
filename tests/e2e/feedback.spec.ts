import { expect, expectPlaying, test, useServer } from './fixtures'
import type { Page, Route } from '@playwright/test'

// 동료 피드백(12/31)으로 고친 것이 다시 어긋나지 않는지 본다.

const card = (page: Page) => page.locator('.card').first()

test.describe('재생하다가 다른 화면으로 가기', () => {
  test('재생 중에 로고를 누르면 소형 플레이어로 이어서 재생한다', async ({ signedIn: page }) => {
    await page.goto('/')
    await card(page).locator('h3 a').click()
    await expectPlaying(page)
    await page.getByRole('link', { name: 'Audivia 홈' }).click()
    const mini = page.getByRole('region', { name: '소형 플레이어' })
    await expect(mini.getByRole('button', { name: '일시정지' })).toBeAttached()
    const at = Number(await mini.getByRole('slider').inputValue())
    await expect.poll(async () => Number(await mini.getByRole('slider').inputValue())).toBeGreaterThan(at)
  })

  test('멈춘 영상은 소형 플레이어로 이어지지 않는다', async ({ signedIn: page }) => {
    await page.goto('/')
    await card(page).locator('h3 a').click()
    await expectPlaying(page)
    await page.getByRole('button', { name: '일시정지', exact: true }).click()
    await page.getByRole('link', { name: 'Audivia 홈' }).click()
    await expect(card(page)).toBeVisible()
    await expect(page.getByRole('region', { name: '소형 플레이어' })).toHaveCount(0)
  })
})

test('재생목록은 새로 고쳐도 남는다', async ({ signedIn: page }) => {
  await page.goto('/')
  await card(page).locator('h3 a').click()
  await page.locator('.next-list .card-more').first().click()
  await page.getByRole('button', { name: '현재 재생목록에 추가' }).click()
  await expect(page.locator('.queue li')).toHaveCount(2)
  await page.reload()
  await expect(page.locator('.queue li')).toHaveCount(2)
})

test('영상을 우클릭하면 메뉴가 나온다', async ({ signedIn: page }) => {
  await page.goto('/#/watch/v1')
  await page.locator('section.player .screen').click({ button: 'right' })
  await expect(page.getByRole('menu', { name: '영상 메뉴' }).getByRole('menuitem', { name: '동영상 URL 복사', exact: true })).toBeVisible()
})

test.describe('카드 미리보기', () => {
  test('마우스를 올리면 소리 없이 재생하고, 떠나면 멈춘다', async ({ signedIn: page }) => {
    await page.goto('/')
    await card(page).hover()
    const preview = page.locator('.preview')
    await expect(preview).toHaveClass(/started/)
    await expect(preview.getByTitle('소리 켜기')).toBeVisible()
    // 마우스로만 쓰는 버튼이라 Tab과 화면 낭독기에서는 빠진다
    await expect(preview).toHaveAttribute('aria-hidden', 'true')
    await expect(preview.locator('button:not([tabindex="-1"])')).toHaveCount(0)
    await page.mouse.move(0, 0)
    await expect(preview).toHaveCount(0)
  })

  test('Esc를 누르면 멈춘다', async ({ signedIn: page }) => {
    await page.goto('/')
    await card(page).hover()
    await expect(page.locator('.preview')).toBeAttached()
    await page.keyboard.press('Escape')
    await expect(page.locator('.preview')).toHaveCount(0)
  })

  test('움직임을 줄인 기기와 키보드 초점에서는 재생하지 않는다', async ({ signedIn: page }) => {
    await page.goto('/')
    await card(page).locator('h3 a').focus()
    await page.waitForTimeout(700)
    await expect(page.locator('.preview')).toHaveCount(0)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await card(page).hover()
    await page.waitForTimeout(700)
    await expect(page.locator('.preview')).toHaveCount(0)
  })
})

test.describe('서버에 연결했을 때', () => {
  const channel = { id: 7, name: '내 요리 채널', picture_url: null, youtube_subscribers: null }
  const video = {
    video_id: 'mine1', title: '내가 올린 영상', description: '', channel, category: '요리', tags: [], duration_ms: 60_000, view_count: 3,
    published_at: '2026-12-30T00:00:00Z', tracks: { description: null, captions: null }, thumbnail_url: null, playback_url: null, license_url: null, credit: null,
    status: 'published', fail_reason: null,
  }
  const other = { ...video, video_id: 'other1', title: '남의 영상', channel: { ...channel, id: 8, name: '이웃 채널' } }
  const changed: object[] = []
  async function answer(route: Route) {
    const { pathname } = new URL(route.request().url())
    const method = route.request().method()
    if (pathname.endsWith('/studio/videos/mine1') && method === 'PATCH') {
      changed.push(route.request().postDataJSON())
      return route.fulfill({ json: { ...video, ...route.request().postDataJSON() } })
    }
    if (pathname.endsWith('/studio/videos')) return route.fulfill({ json: { items: [video], next_page: null } })
    if (pathname.endsWith('/subscription')) return route.fulfill({ json: { subscribed: false, subscriber_count: 0 } })
    if (pathname.endsWith('/videos')) return route.fulfill({ json: { items: [video, other], next_page: null } })
    return route.fulfill({ json: { items: [], next_page: null } })
  }
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('audivia.session', JSON.stringify({ account: 'cook', name: '요리사', token: 'test' })))
    await useServer(page, answer)
    // 스튜디오의 API는 다른 파일에 있다
    await page.route('**/src/studio/studioApi.ts*', async (route) => {
      const response = await route.fetch()
      await route.fulfill({ response, body: (await response.text()).replace('import.meta.env.VITE_API_URL', '""') })
    })
  })

  test('내 채널에는 구독 대신 동영상 관리가 나온다', async ({ page }) => {
    await page.goto(`/#/channel/${encodeURIComponent(channel.name)}`)
    await expect(page.getByRole('link', { name: '동영상 관리' })).toBeVisible()
    await expect(page.getByRole('button', { name: '구독', exact: true })).toHaveCount(0)
    await page.goto(`/#/channel/${encodeURIComponent(other.channel.name)}`)
    await expect(page.locator('.channel-head').getByRole('button', { name: '구독', exact: true })).toBeVisible()
  })

  test('스튜디오에서 내 영상을 보고 고친다', async ({ page }) => {
    await page.goto('/#/studio/content/videos')
    await page.getByRole('button', { name: /^고치기.*내가 올린 영상/ }).click()
    await page.getByLabel('제목 (필수)').fill('새 제목')
    await page.getByRole('button', { name: '저장' }).click()
    await expect(page.getByRole('rowheader', { name: /새 제목/ })).toBeVisible()
    expect(changed.at(-1)).toMatchObject({ title: '새 제목' })
  })

  test('오지 않는 알림은 스위치 대신 준비 중으로 보인다', async ({ page }) => {
    await page.goto('/#/settings/notifications')
    await expect(page.getByRole('switch', { name: '요청한 해설과 자막' })).toBeVisible()
    await expect(page.getByRole('switch')).toHaveCount(1)
    await expect(page.getByText('준비 중', { exact: true })).toHaveCount(6)
  })
})
