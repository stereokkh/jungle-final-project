import { expect, test } from './fixtures'

// #170 스튜디오. 누른 버튼이 사라져도 키보드 초점이 화면 맨 위(<body>)로 떨어지지 않아야 한다.
test('추천 태그를 넣으면 초점이 다음 추천 태그로, 다 넣으면 입력칸으로 간다', async ({ signedIn: page }) => {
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

test('서버와 이어진 방송하기는 스튜디오 틀 안에 나오고 예시 안내가 없다', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('audivia.session', JSON.stringify({ account: 'u1', name: '방송인', token: 't' })))
  await page.route('**/api/v1/studio/live', (route) => route.fulfill({ json: {
    title: '함께 김장', description: '', category: '요리', save_replay: true, detection: null,
    server_url: 'rtmp://localhost/live', stream_key: 'test-key', state: 'off', live: null,
  } }))
  await page.goto('/#/studio')
  await page.getByRole('link', { name: '방송하기', exact: true }).press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: '방송하기' })).toBeFocused()
  await expect(page.getByRole('navigation', { name: '스튜디오 메뉴' })).toBeVisible()
  for (const name of ['1. OBS 연결', '2. 방송 정보', '3. 탐지 영역']) await expect(page.getByRole('region', { name, exact: true })).toBeVisible()
  await expect(page.locator('.st-example')).toHaveCount(0)
})
