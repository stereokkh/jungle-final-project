import { expect, test } from '@playwright/test'
import { useServer } from './fixtures'

// #100 가입 없이 체험 계정으로 시작한다. 계정은 demo1~demo5이고 비밀번호가 없다(docs/interfaces/search.md).

const saved = (page: import('@playwright/test').Page) => page.evaluate(() => ({ tab: sessionStorage.getItem('audivia.session'), kept: localStorage.getItem('audivia.session') }))

test('로그인 화면에서 체험 계정으로 바로 시작한다', async ({ page }) => {
  await page.goto('/#/login')
  await page.getByRole('link', { name: '가입 없이 체험 계정으로 시작' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '체험 계정으로 시작' })).toBeFocused()
  await expect(page.getByText('시청 기록, 구독, 좋아요가 함께 보입니다.')).toBeVisible()

  await page.getByRole('button', { name: '바로 시작' }).click()
  await expect(page.locator('.toast')).toHaveText(/체험 계정으로 시작했습니다\. 계정 이름은 체험 [1-5]입니다\./)
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
  // 여럿이 쓰는 기기에 로그인이 남지 않는다
  const { tab, kept } = await saved(page)
  expect(JSON.parse(tab!).account).toMatch(/^demo[1-5]$/)
  expect(kept).toBeNull()
})

test('안내받은 번호로 시작하고, 실패하면 알린 뒤 다시 누를 수 있다', async ({ page }) => {
  const asked: object[] = []
  let broken = true
  await useServer(page, (route) => {
    const { pathname } = new URL(route.request().url())
    if (!pathname.endsWith('/login') || route.request().method() !== 'POST') return route.fulfill({ json: { items: [], next_page: null } })
    asked.push(route.request().postDataJSON())
    return broken ? route.fulfill({ status: 500, json: {} })
      : route.fulfill({ json: { token: 'test', expires_at: '2099-01-01T00:00:00Z', user: { id: 3, account: 'demo3', name: '체험 3', is_admin: false } } })
  })
  await page.goto('/#/trial')
  const three = page.getByRole('group', { name: '안내받은 번호가 있으면 골라 주세요' }).getByRole('button', { name: '체험 3' })
  await three.click()
  await expect(page.getByRole('alert').filter({ hasText: '체험' })).toHaveText('체험 계정으로 시작하지 못했습니다. 잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요.')
  broken = false
  await three.click()
  await expect(page.locator('.toast')).toContainText('계정 이름은 체험 3입니다.')
  expect(asked).toEqual([{ account: 'demo3', password: '' }, { account: 'demo3', password: '' }])
  expect(JSON.parse((await saved(page)).tab!).token).toBe('test')
})
