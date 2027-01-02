import { expect, expectAnnounced, expectPlaying, test, useServer } from './fixtures'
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

  test('스튜디오에서 내 영상을 지운다. 실패하면 까닭을 알리고 그대로 두며, 준비 중인 영상에는 버튼이 없다', async ({ page }) => {
    const mine = [video, { ...video, video_id: 'mine2', title: '준비 중인 영상', status: 'processing' }, { ...video, video_id: 'mine3', title: '지난 방송' }]
    const deleted: string[] = []
    let failing = true
    await page.route('**/api/v1/studio/videos*', (route) => route.fulfill({ json: { items: mine, next_page: null } }))
    await page.route('**/api/v1/studio/videos/*', async (route) => {
      expect(route.request().method()).toBe('DELETE')
      if (failing) return route.fulfill({ status: 503, json: { error: { code: 'service_unavailable', message: '지우는 영상이 많습니다. 몇 분 뒤에 다시 지워 주세요.' } } })
      await new Promise((done) => setTimeout(done, 500))
      deleted.push(new URL(route.request().url()).pathname.split('/').at(-1)!)
      return route.fulfill({ status: deleted.length === 1 ? 204 : 404, body: deleted.length === 1 ? '' : '{}' }) // 두 번째는 다른 창에서 이미 지웠다
    })
    await page.goto('/#/studio/content/videos')
    const button = (title: string) => page.getByRole('button', { name: new RegExp(`^지우기\\s*: ${title}`) })
    const dialog = page.getByRole('dialog', { name: '이 영상을 지울까요?' })
    await expect(button('내가 올린 영상')).toBeVisible()
    await expect(button('준비 중인 영상')).toHaveCount(0)
    await button('내가 올린 영상').press('Enter')
    await expect(dialog.getByRole('button', { name: '취소' })).toBeFocused()
    const go = dialog.getByRole('button', { name: '지우기' })
    const red = await go.evaluate((element) => getComputedStyle(element).backgroundColor)
    await go.hover() // 마우스를 올려도 흰 글자가 보이게 빨간 바탕 그대로다
    await expect(go).toHaveCSS('background-color', red)
    await go.press('Enter')
    await expect(dialog.getByRole('alert')).toHaveText('지우는 영상이 많습니다. 몇 분 뒤에 다시 지워 주세요.')
    await expect(dialog.getByRole('button', { name: '지우기' })).toBeFocused()

    failing = false
    await page.keyboard.press('Enter')
    await expect(dialog.getByRole('button', { name: '지우는 중' })).toHaveAttribute('aria-disabled', 'true')
    await page.keyboard.press('Enter') // 두 번 눌러도 한 번만 보낸다
    await expect(page.getByRole('rowheader', { name: /내가 올린 영상/ })).toHaveCount(0)
    await expect(button('지난 방송')).toBeFocused() // 지울 수 없는 줄은 건너뛴다
    await expectAnnounced(page, '“내가 올린 영상” 영상을 지웠습니다.')
    expect(deleted).toEqual(['mine1'])

    // 기다리다 창을 닫아도 끝나면 줄이 사라지고, 초점이 화면 맨 위로 떨어지지 않는다
    await page.keyboard.press('Enter')
    await dialog.getByRole('button', { name: '지우기' }).press('Enter')
    await expect(dialog.getByRole('button', { name: '지우는 중' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(button('지난 방송')).toBeFocused()
    await expect(page.getByRole('rowheader', { name: /지난 방송/ })).toHaveCount(0)
    await expect(page.getByRole('heading', { level: 1, name: '동영상' })).toBeFocused()
    await expectAnnounced(page, '“지난 방송” 영상을 지웠습니다.')
  })

  test('지운 영상은 새로고침하지 않아도 홈에 나오지 않는다', async ({ page }) => {
    await page.route('**/api/v1/studio/videos/*', (route) => route.fulfill({ status: 204 }))
    await page.goto('/')
    await expect(page.locator('.card h3 a', { hasText: video.title })).toHaveCount(1)
    await page.evaluate(() => { location.hash = '#/studio/content/videos' })
    await page.getByRole('button', { name: /^지우기/ }).click()
    await page.getByRole('dialog').getByRole('button', { name: '지우기' }).click()
    await expect(page.getByRole('rowheader', { name: /내가 올린 영상/ })).toHaveCount(0)
    await page.evaluate(() => { location.hash = '#/' })
    await expect(page.locator('.card h3 a', { hasText: other.title })).toHaveCount(1)
    await expect(page.locator('.card h3 a', { hasText: video.title })).toHaveCount(0)
  })

  test('오지 않는 알림은 스위치 대신 준비 중으로 보인다', async ({ page }) => {
    await page.goto('/#/settings/notifications')
    await expect(page.getByRole('switch', { name: '요청한 해설과 자막' })).toBeVisible()
    await expect(page.getByRole('switch')).toHaveCount(1)
    await expect(page.getByText('준비 중', { exact: true })).toHaveCount(6)
  })

  test('영상을 신고하면 고른 까닭이 서버로 간다', async ({ page }) => {
    const reports: unknown[] = []
    let status = 429
    await page.route('**/api/v1/videos/*/reports', (route) => {
      reports.push([new URL(route.request().url()).pathname.split('/').at(-2), route.request().postDataJSON()])
      return route.fulfill({ status, body: status === 204 ? '' : '{}' })
    })
    await page.goto('/')
    await page.locator('.card h3 a', { hasText: other.title }).first().focus()
    await page.keyboard.press('Shift+F10')
    await page.getByRole('dialog').getByRole('button', { name: '신고' }).click()
    const dialog = page.getByRole('dialog', { name: '동영상 신고' })
    await dialog.getByRole('button', { name: '신고', exact: true }).click()
    await expect(dialog.getByRole('alert')).toHaveText('신고하는 까닭을 골라 주세요.')
    await expect(dialog.getByRole('radio').first()).toBeFocused()

    await dialog.getByRole('radio', { name: '저작권 침해' }).check()
    await dialog.getByLabel('자세한 내용 (선택)').fill('제 영상이에요.')
    await dialog.getByRole('button', { name: '신고', exact: true }).click()
    await expect(dialog.getByRole('alert')).toHaveText('신고를 너무 많이 보냈습니다. 10분 뒤에 다시 해 주세요.')
    status = 204
    await dialog.getByRole('button', { name: '신고', exact: true }).click()
    await expect(page.getByText('신고했습니다. 운영자가 확인하겠습니다.')).toBeVisible()
    await expect(dialog).toHaveCount(0)
    expect(reports.at(-1)).toEqual([other.video_id, { reason: '저작권 침해', detail: '제 영상이에요.' }])
  })

  test('운영자가 공개를 멈춘 영상은 공개 중지됨으로 보이고 공개하기 버튼이 없다', async ({ page }) => {
    await page.route('**/api/v1/studio/videos*', (route) => route.fulfill({ json: { items: [{ ...video, status: 'hidden' }], next_page: null } }))
    await page.goto('/#/studio/content/videos')
    await expect(page.getByRole('cell', { name: /공개 중지됨.*운영자에게 문의/ })).toBeVisible()
    await expect(page.getByRole('button', { name: /^공개하기/ })).toHaveCount(0)
  })
})

test('이용이 정지된 계정으로 로그인하면 까닭을 알려 준다', async ({ page }) => {
  let reason: string | undefined = '저작권 침해'
  await useServer(page, (route) => route.request().method() === 'POST'
    ? route.fulfill({ status: 403, json: { error: { code: 'suspended', message: '', reason } } })
    : route.fulfill({ json: { items: [], next_page: null } }))
  await page.goto('/#/login')
  await page.getByLabel('아이디', { exact: true }).fill('cook')
  await page.getByLabel('비밀번호', { exact: true }).fill('test-only-value')
  await page.getByRole('button', { name: '아이디로 로그인' }).click()
  await expect(page.getByRole('alert')).toHaveText('이용이 정지된 계정입니다. 정지 사유: 저작권 침해. 운영자에게 문의해 주세요.')
  reason = undefined // 사유를 적기 전에 정지한 계정
  await page.getByRole('button', { name: '아이디로 로그인' }).click()
  await expect(page.getByRole('alert')).toHaveText('이용이 정지된 계정입니다. 운영자에게 문의해 주세요.')
})
