import type { Page } from '@playwright/test'
import { expect, expectAnnounced, test, useServer } from './fixtures'

// #100 공통 예외 처리. 문구는 docs/ux-messages.md를 따른다.

// 파일 하나의 함수가 화면을 그릴 때 오류를 내게 한다. window.fixed를 켜면 고쳐진다.
async function breakScreen(page: Page, file: string, start: string) {
  await page.route(`**/src/${file}*`, async (route) => {
    const response = await route.fetch()
    const code = await response.text()
    expect(code).toContain(start)
    await route.fulfill({ response, body: code.replace(start, `${start} if (!window.fixed) throw new Error('시험으로 낸 오류');`) })
  })
}
const fix = (page: Page) => page.evaluate(() => { Object.assign(window, { fixed: true }) })
const STOPPED = '화면을 보여 주지 못했습니다'

test('화면 하나가 멈춰도 메뉴는 그대로이고, 다시 시도하거나 다른 화면으로 갈 수 있다', async ({ signedIn: page }) => {
  await breakScreen(page, 'pages/LivesPage.tsx', 'export default function LivesPage() {')
  await page.goto('/#/live')
  const title = page.getByRole('heading', { level: 1, name: STOPPED })
  await expect(title).toBeFocused()
  await expect(page).toHaveTitle(`${STOPPED} - Audivia`)
  await expect(page.getByRole('searchbox').or(page.getByRole('combobox')).first()).toBeVisible()

  // 고쳐지지 않았으면 다시 눌러도 같은 안내를 읽는다
  await page.getByRole('button', { name: '다시 시도' }).click()
  await expect(title).toBeFocused()

  // 다른 화면으로 가면 안내가 사라진다
  await page.getByRole('link', { name: '홈으로 이동' }).click()
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
  await expect(title).toHaveCount(0)

  await page.goBack()
  await expect(title).toBeFocused()
  await fix(page)
  await page.getByRole('button', { name: '다시 시도' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '라이브' })).toBeFocused()
})

test('스튜디오 화면 하나가 멈춰도 스튜디오 메뉴로 다른 화면에 갈 수 있다', async ({ page }) => {
  await breakScreen(page, 'studio/RevenuePage.tsx', 'export default function RevenuePage() {')
  await page.goto('/#/studio/revenue')
  await expect(page.getByRole('heading', { level: 1, name: STOPPED })).toBeFocused()
  await page.getByRole('navigation', { name: '스튜디오 메뉴' }).getByRole('link', { name: '대시보드' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '대시보드' })).toBeVisible()
})

test('위쪽 줄까지 멈춰도 하얀 화면 대신 안내가 나오고 다시 시도할 수 있다', async ({ signedIn: page }) => {
  await breakScreen(page, 'app/TopBar.tsx', await topBarStart(page))
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: STOPPED })).toBeFocused()
  await fix(page)
  await page.getByRole('button', { name: '다시 시도' }).click()
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
})
async function topBarStart(page: Page) {
  const code = await (await page.request.get('/src/app/TopBar.tsx')).text()
  return code.match(/export default function TopBar\([^)]*\) \{/)![0]
}

test('인터넷이 끊기면 이어질 때까지 알리고, 이어지면 알려 준다', async ({ signedIn: page, context }) => {
  await page.goto('/')
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
  const bar = page.locator('.offline')
  await expect(bar).toHaveCount(0)

  await context.setOffline(true)
  await expect(bar).toHaveText('인터넷 연결이 끊겼습니다. 연결을 확인해 주세요.')
  await expectAnnounced(page, '인터넷 연결이 끊겼습니다.')

  await context.setOffline(false)
  await expect(bar).toHaveCount(0)
  await expect(page.locator('.toast')).toHaveText('인터넷에 다시 연결됐습니다.')
})

const SERVER = '잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요.'
const NETWORK = '인터넷 연결을 확인하고 다시 시도해 주세요.'

test('목록을 받지 못하면 서버 오류와 연결 끊김을 나눠 알리고, 다시 시도하면 받는다', async ({ page }) => {
  let answer: 'error' | 'cut' | 'ok' = 'error'
  await useServer(page, (route) => (answer === 'cut' ? route.abort() : route.fulfill(answer === 'ok' ? { json: { items: [], next_page: null } } : { status: 500, json: {} })))
  await page.goto('/#/live')
  const alert = page.getByRole('alert').filter({ hasText: '라이브' })
  await expect(alert).toContainText(`라이브 목록을 불러오지 못했습니다. ${SERVER}`)
  answer = 'cut'
  await alert.getByRole('button', { name: '다시 시도' }).click()
  await expect(alert).toContainText(`라이브 목록을 불러오지 못했습니다. ${NETWORK}`)
  answer = 'ok'
  await alert.getByRole('button', { name: '다시 시도' }).click()
  await expect(page.getByText('지금 방송 중인 라이브가 없습니다.')).toBeVisible()
})

test('영상을 받지 못하면 까닭을 알리고, 다시 시도한 뒤 플레이어로 초점이 간다', async ({ page }) => {
  let broken = true
  await useServer(page, (route) => {
    if (!new URL(route.request().url()).pathname.endsWith('/videos/v1')) return route.fulfill({ json: { items: [], next_page: null } })
    return broken ? route.fulfill({ status: 503, json: {} }) : route.fulfill({ json: {
      video_id: 'v1', title: '다시 받은 영상', description: '', channel: { name: '채널' }, category: '요리', duration_ms: 200_000,
      view_count: 0, published_at: '2026-12-01T00:00:00Z', tracks: { description: null, captions: null },
      thumbnail_url: null, playback_url: null, license_url: null, credit: null,
    } })
  })
  await page.goto('/#/watch/v1')
  await expect(page.getByRole('heading', { level: 1, name: '영상을 불러오지 못했습니다' })).toBeVisible()
  await expect(page.locator('main')).toContainText(SERVER)
  broken = false
  await page.getByRole('button', { name: '다시 시도' }).click()
  // 기본 화면은 영상을 열면 플레이어로 초점이 간다(#280). 플레이어 이름에 영상 제목이 들어 있어 화면 낭독기가 제목을 읽는다
  await expect(page.getByRole('heading', { level: 1, name: '다시 받은 영상' })).toBeVisible()
  await expect(page.getByRole('region', { name: /다시 받은 영상/ })).toBeFocused()
})
