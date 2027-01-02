import { expect, expectAnnounced, test } from './fixtures'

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

test('방송 중 화면의 단축키가 버튼에 적힌 대로 동작하고, 끄면 알리지 않는다', async ({ page }) => {
  await page.goto('/#/studio/live/on')
  const restrict = page.getByRole('button', { name: /^활동 제한\s*: 시청자1/ })
  await expect(restrict).not.toHaveAttribute('aria-keyshortcuts')

  await page.getByRole('button', { name: '접근성 창 열기' }).click()
  for (const name of [/^시각 지원/, /^청각 지원/, /^단축키/]) await page.locator('dialog').getByRole('switch', { name }).click()
  await page.keyboard.press('Escape')

  await expect(page.getByText('채팅 듣기: 꺼짐 · 속도 1.5배')).toBeVisible()
  await expect(page.getByText('지금 읽는 중')).toHaveCount(0)
  await page.keyboard.press('Alt+4')
  await page.keyboard.press('Alt+6')
  await expect(page.getByText('채팅 듣기: 켜짐 · 속도 1.75배')).toBeVisible()
  await expect(page.getByText(/^지금 읽는 중/)).toBeVisible()

  await page.keyboard.press('Alt+0')
  await expect(page.getByText('시청자1 · 5분 전 · 시청자에게 “곧 답할게요” 표시 중')).toBeVisible()
  await expect(restrict).toHaveAttribute('aria-keyshortcuts', 'Alt+7')
  await page.keyboard.press('Alt+7')
  await expect(page.getByRole('dialog', { name: '시청자1님의 활동을 제한할까요?' })).toBeVisible()
})

test('리허설은 [리허설 시작]을 눌러야 시작하고, 초점이 제목으로 간다', async ({ page }) => {
  await page.goto('/#/studio/live/rehearsal')
  await expect(page.getByText('방송 전 점검')).toBeVisible()
  await expect(page.getByRole('button', { name: '리허설 끝내기' })).toHaveCount(0)
  await page.getByRole('button', { name: '리허설 시작' }).press('Enter')
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused()
  await expect(page.getByRole('heading', { name: /^리허설 중 · 0분/ })).toBeVisible()
  await page.getByRole('button', { name: '리허설 끝내기' }).press('Enter')
  await expect(page.getByRole('button', { name: '리허설 시작' })).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused()
})

test('활동 제한 결과 창이 풀리는 시각을 기간에 맞게 알려 준다', async ({ page }) => {
  await page.clock.setFixedTime(new Date(2026, 11, 31, 16, 4))
  await page.goto('/#/studio/live/on')
  for (const [period, text] of [
    ['10분', '10분 동안 채팅을 쓸 수 없어요. (16:14까지)'],
    ['하루', '하루 동안 채팅을 쓸 수 없어요. (내일 16:04까지)'],
    ['풀어 줄 때까지', '풀어 줄 때까지 채팅을 쓸 수 없어요.'],
  ]) {
    await page.getByRole('button', { name: /^활동 제한\s*: 시청자1/ }).click()
    await page.getByRole('button', { name: period, exact: true }).click()
    await page.getByRole('button', { name: '제한하기' }).click()
    await expect(page.getByText(text, { exact: true })).toBeVisible()
    await page.getByRole('button', { name: '되돌리기' }).click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  }
})

test('버튼을 누른 결과가 화면 낭독기뿐 아니라 눈에도 보인다', async ({ page }) => {
  await page.goto('/#/studio/content/lives')
  const result = page.getByRole('status').filter({ hasText: '준비 중입니다.' })
  await page.getByRole('button', { name: /^고치기/ }).first().click()
  await expect(result.getByText('고치기 화면은 아직 준비 중입니다.')).toBeInViewport({ ratio: 1 })
  expect((await result.boundingBox())!.width).toBeGreaterThan(100) // 눈에 보이지 않는 1px 영역이 아니다
})

// #348. 되돌릴 수 없는 일이라 [취소]에서 시작하고, 지운 뒤에는 다음 줄로 간다
test('다시보기를 지우기 전에 한 번 더 묻고, 취소하면 그대로 남는다', async ({ page }) => {
  await page.goto('/#/studio/content/lives')
  const button = (title: string) => page.getByRole('button', { name: new RegExp(`^지우기\\s*: ${title}`) })
  const dialog = page.getByRole('dialog', { name: '이 영상을 지울까요?' })
  await button('함께 만드는 김장').press('Enter')
  await expect(dialog).toHaveAccessibleDescription(/함께 만드는 김장.*지운 영상은 되돌릴 수 없습니다\. 해설, 자막, 댓글도 함께 지워지며, 오늘 올릴 수 있는 횟수에는 그대로 포함됩니다\./)
  await expect(dialog.getByRole('button', { name: '취소' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('dialog')).toHaveCount(0) // 닫힌 창이 문서에서도 사라진 뒤에 다음 키를 누른다
  await expect(button('함께 만드는 김장')).toBeFocused()

  await page.keyboard.press('Enter')
  await expect(dialog).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('dialog')).toHaveCount(0)
  await expect(button('함께 만드는 김장')).toBeFocused()

  await page.keyboard.press('Enter')
  await dialog.getByRole('button', { name: '지우기' }).press('Enter')
  await expect(button('함께 만드는 김장')).toHaveCount(0)
  await expect(button('퇴근길 질문')).toBeFocused()
  await expectAnnounced(page, '“함께 만드는 김장” 영상을 지웠습니다.')
  await expect(button('퇴근길 질문')).toBeFocused()

  // 남은 줄을 모두 지워도 초점이 화면 맨 위로 떨어지지 않는다
  for (const title of ['퇴근길 질문', '반찬 라이브', '두부 요리 모음', '첫눈 오는 날 찌개', '겨울 국 끓이기']) {
    await button(title).press('Enter')
    await dialog.getByRole('button', { name: '지우기' }).press('Enter')
    await expect(button(title)).toHaveCount(0)
  }
  await expect(page.getByRole('heading', { level: 1, name: '라이브 스트리밍' })).toBeFocused()
})
