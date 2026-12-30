import { expect, test } from '@playwright/test'

// #170 스튜디오. 누른 버튼이 사라져도 키보드 초점이 화면 맨 위(<body>)로 떨어지지 않아야 한다.
test('추천 태그를 넣으면 초점이 다음 추천 태그로, 다 넣으면 입력칸으로 간다', async ({ page }) => {
  await page.goto('/#/studio/live')
  await page.getByRole('button', { name: '+ #저녁메뉴 넣기' }).press('Enter')
  await expect(page.getByRole('button', { name: '+ #간단요리 넣기' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByLabel(/^해시태그/)).toBeFocused()
})

test('줄을 지우거나 버튼이 글자로 바뀌면 초점이 바로 다음 버튼으로 간다', async ({ page }) => {
  await page.goto('/#/studio/viewers/restricted')
  await page.getByRole('button', { name: /^풀기\s*: 시청자9/ }).press('Enter')
  await expect(page.getByRole('button', { name: /^채팅 보기\s*: 시청자21/ })).toBeFocused()

  await page.goto('/#/studio/viewers/subscribers')
  await page.getByRole('button', { name: /^고마움 전하기\s*: 시청자5/ }).press('Enter')
  await expect(page.getByRole('button', { name: /^활동 제한\s*: 시청자5/ })).toBeFocused()

  page.on('dialog', (dialog) => dialog.accept())
  await page.goto('/#/studio/viewers/managers')
  for (const name of ['김하늘', '박도윤', '이서연']) await page.getByRole('button', { name: new RegExp(`^그만 맡기기\\s*: ${name}`) }).press('Enter')
  await expect(page.locator('body')).not.toBeFocused()
})
