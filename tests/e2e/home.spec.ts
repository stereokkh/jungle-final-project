import { expect, test } from './fixtures'

// 시청자 화면 피드백(#326). 고친 것이 다시 돌아가지 않게 본다.

test('영상을 보고 뒤로 오면 누른 영상이 같은 자리에 있다', async ({ signedIn: page }) => {
  await page.goto('/')
  const card = page.locator('main li h3 a').nth(5)
  const path = await card.getAttribute('href')
  await page.evaluate(() => window.scrollTo(0, 500))
  await card.click()
  await expect(page.locator('.video-title')).toBeVisible()
  await page.goBack()
  await expect(page.locator('main li h3 a').nth(5)).toHaveAttribute('href', path!)
  await expect(page.locator('main li h3 a').nth(5)).toBeFocused()
  await expect(page.locator('main li h3 a').nth(5)).toBeInViewport()
})

test('더보기 창 아래에 빈 자리와 스크롤바가 없다', async ({ signedIn: page }) => {
  await page.goto('/')
  await page.locator('main li h3 a').first().focus()
  await page.keyboard.press('Shift+F10')
  const menu = page.locator('dialog[open]')
  await expect(menu.getByRole('button', { name: '신고' })).toBeVisible()
  expect(await menu.evaluate((element) => element.scrollHeight - element.clientHeight)).toBe(0)
})

test('검색창에 글자를 쳐도 본문이 움직이지 않는다', async ({ signedIn: page }) => {
  await page.goto('/')
  await expect(page.locator('main li h3 a').first()).toBeVisible()
  await page.evaluate(() => { window.scrollTo(0, 400); document.getElementById('search-input')!.focus() })
  await page.keyboard.type('김장 순서')
  expect(await page.evaluate(() => window.scrollY)).toBe(400)
})

test('추천 검색어는 영상 제목이 아니라 검색어이고, 고르면 그 말로 찾는다', async ({ signedIn: page }) => {
  await page.goto('/')
  await expect(page.locator('main li h3 a').first()).toBeVisible()
  await page.getByRole('combobox', { name: '검색' }).fill('김장')
  const words = page.getByRole('listbox', { name: '추천 검색어' }).getByRole('option')
  await expect(words.nth(0)).toHaveText('김장')
  await expect(words.nth(1)).toHaveText('김장 양념') // 두 채널이 쓰는 말이 한 채널만 쓰는 말보다 앞이다
  await expect(words.filter({ hasText: '김장 담그는 법' })).toHaveCount(1)
  await expect(words.filter({ hasText: '김장 양념 비율 정리' })).toHaveCount(0) // 영상 제목
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('combobox', { name: '검색' })).toHaveValue('김장 양념')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/q=%EA%B9%80%EC%9E%A5\+%EC%96%91%EB%85%90/)
  await expect(page.locator('main li h3 a').first()).toBeVisible()
})

test('추천에서 뺀 영상을 설정에서 되돌린다', async ({ signedIn: page }) => {
  await page.goto('/')
  const card = page.locator('main li h3 a').nth(1)
  const path = await card.getAttribute('href')
  await card.focus()
  await page.keyboard.press('Shift+F10')
  await page.getByRole('button', { name: '관심 없음' }).click()
  await expect(page.getByRole('button', { name: '실행취소' })).toBeFocused()

  await page.goto('/#/settings/recommend')
  await page.getByRole('button', { name: /다시 추천받기$/ }).click()
  await expect(page.getByRole('heading', { name: '관심 없는 영상' })).toBeFocused()
  await page.goto('/#/')
  await expect(page.locator(`main li h3 a[href="${path}"]`)).toBeAttached()
})

test('메뉴 아래의 약관과 안내가 열린다', async ({ signedIn: page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  for (const name of ['이용약관', '개인정보처리방침', '접근성 안내']) {
    await page.getByRole('navigation', { name: '주 메뉴' }).getByRole('link', { name }).click()
    await expect(page.getByRole('heading', { level: 1, name })).toBeFocused()
  }
})
