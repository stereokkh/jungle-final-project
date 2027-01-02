import { expect, test, type Page } from '@playwright/test'
import { expectAnnounced } from './fixtures'

// 관리자 화면(#83, #108): 키보드만으로 쓸 때 초점이 사라지지 않고, 바뀐 것이 글로 알려지는지 본다. API 답은 가짜다.
const at = (hour: number) => `2026-12-29T0${hour}:00:00Z`
const total = { cost_usd: '1', calls: 1, unknown_calls: 0, unpriced_calls: 0 }
const video = {
  video_id: 'v', title: '영상', channel: '채널', origin: 'upload', license: null, category: '기타', status: 'published',
  description_status: 'done', captions_status: 'failed', has_audio: true, duration_ms: 60_000, view_count: 1, created_at: at(1), fail_reason: null,
}
const costs = {
  total, parts: [{ part: 'sound', ...total }], video_count: 1, video_total: total, video_parts: [], next_page: null,
  ten_minutes: { videos: 0, description: null, sound: null }, items: [{ ...video, ...total, parts: [] }],
}
const stats = {
  now: at(2), since: at(0), routes: [], errors: [], ai: [], jobs: [], problems: [], servers: {}, server_series: { main: [], live: [] },
  api: { calls: 9, errors: 0, rejected: 0, p95_ms: 10, peak: null, started_at: at(0), db_ms: 1, counting: true },
  series: [5, 1, 3].map((api_calls, i) => ({ at: at(i), api_calls, api_errors: 0, ai_calls: 0, ai_cost_usd: 0 })),
}

// 서버를 흉내 낸다. 영상과 신고의 값은 버튼을 누르면 바뀐다.
async function fakeServer(page: Page) {
  const now = { ...video }
  const report = { id: 1, reason: '저작권 침해', detail: '', created_at: at(1), closed_at: null as string | null }
  const person = { id: 7, name: '하나', kind: 'member', channel: null, videos: 0, created_at: at(1), suspended_at: null as string | null, suspended_reason: null as string | null }
  const server = { statsStatus: 200, posts: [] as string[] }
  await page.route('**/api/v1/**', (route) => {
    const request = route.request()
    const { pathname, searchParams } = new URL(request.url())
    const path = pathname.split('/api/v1')[1]
    if (path === '/login') {
      const { account, password } = request.postDataJSON()
      return route.fulfill(password === 'right' ? { json: { token: 't', user: { is_admin: account === 'admin' } } } : { status: 401, json: {} })
    }
    if (path === '/logout') return route.fulfill({ status: 204 })
    if (request.method() === 'POST') {
      server.posts.push(path)
      if (path.endsWith('/retry')) now.captions_status = 'queued'
      if (path.endsWith('/hide')) now.status = 'hidden'
      if (path.endsWith('/show')) now.status = 'published'
      if (path.endsWith('/close')) report.closed_at = at(2)
      if (path.endsWith('/suspend')) Object.assign(person, { suspended_at: at(2), suspended_reason: request.postDataJSON().reason })
      if (path.endsWith('/restore')) Object.assign(person, { suspended_at: null, suspended_reason: null })
      return route.fulfill({ json: {} })
    }
    if (path === '/admin/overview') {
      const failed = now.captions_status === 'failed' ? 1 : 0
      return route.fulfill({ json: {
        now: at(2), month_start: at(0), failed: { videos: failed, convert: 0, description: 0, captions: failed, titles: ['영상'] },
        processing: 0, queued: 0, new_reports: report.closed_at ? 0 : 1, last_report_at: at(1), unpriced_titles: [], recent: [now],
      } })
    }
    if (path === '/admin/aws') return route.fulfill({ json: { fetched_at: null, data: null, error: null } })
    if (path === '/admin/stats') return route.fulfill({ status: server.statsStatus, json: stats })
    if (path === '/admin/costs') return route.fulfill({ json: costs })
    if (path === '/admin/costs/v') return route.fulfill({ json: { ...now, ...total, parts: [], failed_calls: 0, calls_after_publish: 0, items: [] } })
    if (path === '/admin/reports') return route.fulfill({ json: { items: [{ ...report, video: now }], counts: { all: 1, new: 1, closed: 0 }, next_page: null } })
    if (path === '/admin/users') return route.fulfill({ json: { items: [person], counts: { all: 1, member: 1, demo: 0, admin: 0 }, next_page: null } })
    const next_page = searchParams.get('page') === '1' ? 2 : null
    return route.fulfill({ json: { items: [now], counts: { all: 1, failed: 1, processing: 0, queued: 0, done: 0, waiting: 0 }, next_page } })
  })
  return server
}

async function login(page: Page) {
  await page.goto('/admin.html')
  await page.getByLabel('아이디').fill('admin')
  await page.getByLabel('비밀번호').fill('right')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: '대시보드' })).toBeFocused()
}

test('관리자만 로그인한다', async ({ page }) => {
  await fakeServer(page)
  await page.goto('/admin.html')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: '본문 바로가기' })).toBeFocused()

  const password = page.getByLabel('비밀번호')
  await page.getByLabel('아이디').fill('hana2027')
  await password.fill('wrong')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('alert')).toHaveText('아이디나 비밀번호가 맞지 않습니다. 다시 확인해 주세요.')
  await expect(password).toBeFocused()

  await password.fill('right')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: '관리자만 볼 수 있는 화면입니다' })).toBeFocused()
  await page.getByRole('button', { name: '다른 계정으로 로그인' }).press('Enter')
  await expect(page.getByRole('heading', { name: '관리자 로그인' })).toBeFocused()

  await login(page)
  await page.getByRole('button', { name: '로그아웃' }).press('Enter')
  await expect(page.getByRole('heading', { name: '관리자 로그인' })).toBeFocused()
})

test('실패한 자막을 다시 처리하고 영상의 공개를 멈춘다', async ({ page }) => {
  const server = await fakeServer(page)
  await login(page)
  await page.getByRole('link', { name: '처리 현황 보기' }).press('Enter')
  await expect(page.getByRole('heading', { name: '영상 처리 현황' })).toBeFocused()
  await expect(page).toHaveTitle('영상 처리 현황 - Audivia 관리자')
  await expect(page.getByRole('button', { name: '실패 1' })).toHaveAttribute('aria-pressed', 'true')

  const retry = page.getByRole('button', { name: '영상 다시 처리' })
  await retry.press('Enter')
  await expect(page.getByRole('heading', { name: '자막을 다시 만들까요?' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.locator('dialog')).toHaveCount(0) // 다 닫힌 뒤에 다시 연다
  await expect(retry).toBeFocused()
  expect(server.posts).toEqual([])
  await retry.press('Enter')
  await page.getByRole('button', { name: '다시 처리하기' }).press('Enter')
  await expectAnnounced(page, '자막을 다시 만듭니다.')
  await expect(page.getByRole('heading', { name: '영상 처리 현황' })).toBeFocused() // 누른 버튼이 사라졌다

  await page.getByRole('link', { name: '영상 관리' }).press('Enter')
  await page.getByRole('button', { name: '영상 공개 중지' }).press('Enter')
  await expectAnnounced(page, '공개를 멈췄습니다.')
  await expect(page.getByRole('button', { name: '영상 다시 공개' })).toBeFocused()

  const next = page.getByRole('button', { name: '다음' })
  await next.press('Enter')
  await expect(page.getByText('2쪽')).toBeVisible()
  await expect(next).toBeFocused()
  await expect(next).toBeDisabled()
})

test('신고를 보고 공개를 멈추면 신고도 끝난다', async ({ page }) => {
  const server = await fakeServer(page)
  await login(page)
  await page.getByRole('link', { name: /신고 관리.*새 신고 1/ }).press('Enter')
  await page.getByRole('button', { name: '공개 중지' }).press('Enter')
  await expectAnnounced(page, '공개를 멈추고 신고를 끝냈습니다.')
  expect(server.posts).toEqual(['/admin/videos/v/hide', '/admin/reports/1/close'])
  await expect(page.getByRole('heading', { name: '신고 관리' })).toBeFocused()
  await expect(page.getByRole('link', { name: '신고 관리', exact: true })).toBeVisible() // 메뉴의 숫자도 사라진다
})

test('사유를 골라야 이용을 정지하고, 다시 허용하면 사유가 사라진다', async ({ page }) => {
  const server = await fakeServer(page)
  await login(page)
  await page.getByRole('link', { name: '사용자 관리' }).press('Enter')
  const open = page.getByRole('button', { name: '하나 이용 정지' })
  await open.press('Enter')
  await expect(page.getByRole('heading', { name: '이용을 정지할까요?' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.locator('dialog')).toHaveCount(0) // 다 닫힌 뒤에 다시 연다
  await expect(open).toBeFocused()

  await open.press('Enter')
  const suspend = page.getByRole('dialog').getByRole('button', { name: '이용 정지' })
  await suspend.press('Enter')
  await expect(page.getByRole('dialog').getByRole('alert')).toHaveText('정지 사유를 골라 주세요.')
  await expect(page.getByRole('radio', { name: '저작권 침해' })).toBeFocused()
  expect(server.posts).toEqual([])
  await page.keyboard.press('ArrowDown')
  await suspend.press('Enter')
  await expectAnnounced(page, '이용을 정지했습니다.')
  const row = page.getByRole('row', { name: /^하나/ })
  await expect(row).toContainText('이용 정지됨부적절한 영상')

  const restore = page.getByRole('button', { name: '하나 다시 허용' })
  await expect(restore).toBeFocused()
  await restore.press('Enter')
  await expectAnnounced(page, '다시 쓸 수 있게 했습니다.')
  await expect(row).not.toContainText('부적절한 영상')
  expect(server.posts).toEqual(['/admin/users/7/suspend', '/admin/users/7/restore'])
})

test('서비스 현황을 키보드만으로 쓴다', async ({ page }) => {
  const server = await fakeServer(page)
  await login(page)
  await page.getByRole('link', { name: '서비스 현황' }).press('Enter')
  await expect(page.getByRole('heading', { name: '서비스 현황', exact: true })).toBeFocused()
  await expectAnnounced(page, '현황을 불러왔습니다.')

  const refresh = page.getByRole('button', { name: '새로 고침', exact: true })
  server.statsStatus = 500
  await refresh.press('Enter')
  await expect(page.getByRole('alert')).toContainText('잠시 문제가 생겼습니다.')
  await expect(refresh).toBeFocused()
  server.statsStatus = 200

  await page.getByRole('link', { name: /^API 호출/ }).press('Enter')
  await expect(page.getByRole('region', { name: '기능별 API 호출' })).toBeFocused()

  const chart = page.getByRole('slider', { name: /API 호출 추이/ })
  await expect(chart).toHaveAttribute('aria-valuetext', /^가장 많은 때 .* 5번$/)
  await chart.press('End')
  await expect(chart).toHaveAttribute('aria-valuetext', /3번$/)
  await chart.press('ArrowLeft')
  await expect(chart).toHaveAttribute('aria-valuetext', /1번$/)
})
