import { expect, expectAnnounced, test } from './fixtures'

// #170 방송하기 화면. 서버의 답은 가짜로 만든다(예시 모드에는 방송하기 API가 없다).

test('방송하기: 로그인하지 않으면 로그인 안내가 나온다', async ({ page }) => {
  await page.goto('/#/studio/live')
  await expect(page.getByRole('heading', { level: 1, name: '로그인하고 방송을 시작하세요' })).toBeVisible()
})

test('방송하기: 키보드와 숫자로 탐지 영역을 정하고 저장한다', async ({ page }) => {
  let saved: Record<string, unknown> = {
    title: '함께 김장', description: '', category: '요리', save_replay: true, detection: null,
    server_url: 'rtmp://localhost/live', stream_key: 'test-key', state: 'off', live: null,
  }
  await page.addInitScript(() => localStorage.setItem('audivia.session', JSON.stringify({ account: 'u1', name: '방송인', token: 't' })))
  await page.route('**/api/v1/studio/live', async (route) => {
    if (route.request().method() === 'PATCH') saved = { ...saved, ...route.request().postDataJSON() }
    await route.fulfill({ json: saved })
  })
  await page.goto('/#/studio/live')
  await expect(page.getByText('test-key')).toHaveCount(0) // 송출 키는 화면에 보이지 않는다

  // 방송 전에 게임 창에서 한 장을 가져와 바탕으로 깐다
  await page.evaluate(() => {
    navigator.mediaDevices.getDisplayMedia = async () => {
      const board = document.createElement('canvas')
      board.width = 640
      board.height = 360
      const brush = board.getContext('2d')!
      setInterval(() => brush.fillRect(0, 0, 640, 360), 50)
      return board.captureStream()
    }
  })
  await page.getByRole('button', { name: '게임 창에서 가져오기' }).click()
  await expectAnnounced(page, '고른 창의 화면을 가져왔습니다.')
  expect(await page.locator('canvas').evaluate((board: HTMLCanvasElement) => [board.width, board.height])).toEqual([640, 360])

  const add = page.getByRole('button', { name: '+ 글자를 읽을 영역 추가' })
  await add.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('textbox', { name: '이름' })).toBeFocused()
  await page.keyboard.type('점수판')
  await page.getByRole('spinbutton', { name: '점수판 왼쪽(%)' }).fill('90') // 너비가 30%라 70%까지만 간다
  await page.keyboard.press('Tab')
  await expect(page.getByRole('spinbutton', { name: '점수판 왼쪽(%)' })).toHaveValue('70')

  await add.click()
  await page.getByRole('textbox', { name: '이름' }).last().fill('[점수판] ')
  await page.getByRole('button', { name: '탐지 영역 저장' }).click()
  await expect(page.getByRole('textbox', { name: '이름' }).last()).toBeFocused() // 이름이 겹치면 그 칸으로 간다
  await page.getByRole('button', { name: /지우기$/ }).last().click()
  await expect(add).toBeFocused()

  await page.getByRole('button', { name: '탐지 영역 저장' }).click()
  await expectAnnounced(page, '저장했습니다. 다음 방송부터 이 영역을 살핍니다.')
  await expect(page.getByRole('button', { name: '탐지 영역 저장' })).toBeFocused()
  const { ocr, pixel, object } = saved.detection as { ocr: { name: string; box: number[] }[]; pixel: []; object: null }
  expect(ocr.map(({ name }) => name)).toEqual(['점수판'])
  expect(ocr[0].box.map((side) => Math.round(side * 100))).toEqual([70, 40, 100, 50])
  expect([pixel, object]).toEqual([[], null])
})
