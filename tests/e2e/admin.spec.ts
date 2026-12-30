import { expect, test } from '@playwright/test'
import { expectAnnounced } from './fixtures'

// 관리자 화면(#108): 키보드만으로 쓸 때 초점이 사라지지 않고, 바뀐 것이 글로 알려지는지 본다. API 답은 가짜다.
const at = (hour: number) => `2026-12-29T0${hour}:00:00Z`
const total = { cost_usd: '1', calls: 1, unknown_calls: 0 }
const stats = {
  now: at(2), since: at(0), routes: [], errors: [], ai: [], jobs: [], problems: [], servers: {}, server_series: { main: [], live: [] },
  api: { calls: 9, errors: 0, rejected: 0, p95_ms: 10, peak: null, started_at: at(0), db_ms: 1, counting: true },
  series: [5, 1, 3].map((api_calls, i) => ({ at: at(i), api_calls, api_errors: 0, ai_calls: 0, ai_cost_usd: 0 })),
}

test('관리자 화면을 키보드만으로 쓴다', async ({ page }) => {
  let statsStatus = 200
  await page.route('**/api/v1/**', (route) => {
    const { pathname, searchParams } = new URL(route.request().url())
    if (pathname.endsWith('/login')) {
      const right = route.request().postDataJSON().password === 'right'
      return route.fulfill(right ? { json: { token: 't' } } : { status: 401, json: {} })
    }
    if (pathname.endsWith('/admin/aws')) return route.fulfill({ json: { fetched_at: null, data: null, error: null } })
    if (pathname.endsWith('/admin/stats')) return route.fulfill({ status: statsStatus, json: stats })
    const next_page = searchParams.get('page') === '1' ? 2 : null
    return route.fulfill({ json: { total, parts: [], next_page, items: [{ ...total, video_id: 'v', title: '영상', parts: [] }] } })
  })
  await page.goto('/admin.html')

  const password = page.getByLabel('관리자 비밀번호')
  await password.fill('wrong')
  await page.keyboard.press('Tab')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('alert')).toHaveText('비밀번호가 틀렸습니다.')
  await expect(password).toBeFocused()

  await password.fill('right')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: '서비스 현황', exact: true })).toBeFocused()
  await expectAnnounced(page, '현황을 불러왔습니다.')

  const refresh = page.getByRole('button', { name: '새로 고침', exact: true })
  statsStatus = 500
  await refresh.press('Enter')
  await expect(page.getByRole('alert')).toContainText('잠시 문제가 생겼습니다.')
  await expect(refresh).toBeFocused()
  statsStatus = 200

  const chart = page.getByRole('slider', { name: /API 호출 추이/ })
  await expect(chart).toHaveAttribute('aria-valuetext', /^가장 많은 때 .* 5번$/)
  await chart.press('End')
  await expect(chart).toHaveAttribute('aria-valuetext', /3번$/)
  await chart.press('ArrowLeft')
  await expect(chart).toHaveAttribute('aria-valuetext', /1번$/)

  const next = page.getByRole('button', { name: '다음' })
  await next.press('Enter')
  await expect(page.getByText('2쪽')).toBeVisible()
  await expect(next).toBeFocused()
  await expect(next).toBeDisabled()

  await page.getByRole('button', { name: '로그아웃' }).press('Enter')
  await expect(page.getByRole('heading', { name: '서비스 현황 로그인' })).toBeFocused()
})
