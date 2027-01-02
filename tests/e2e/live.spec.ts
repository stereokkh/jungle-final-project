import type { Page } from '@playwright/test'
import { expect, expectAnnounced, test, useServer } from './fixtures'

// #103 핵심 흐름 E2E: 라이브 채팅과 후원(별풍선)
// 라이브를 열고 → 채팅을 보내고 → 후원 창에서 금액과 메시지를 정해 시연용 결제를 하면 → 채팅 목록에 후원이 보인다.
// 결제는 아직 연결하지 않아서, 후원은 채팅에만 보이고 실제로 돈이 나가지 않는다(features/live/DonateDialog.tsx).

test('라이브: 채팅을 보내고 후원하면 채팅 목록에 보인다', async ({ signedIn: page }) => {
  await page.goto('/#/live/l1')
  await expect(page.getByRole('heading', { level: 1, name: '함께 만드는 김장, 질문 받아요' })).toBeVisible()
  const chat = page.getByRole('region', { name: '실시간 채팅' })
  const list = chat.getByRole('region', { name: '채팅 목록' })

  // 채팅 보내기: Enter로 보내면 목록 맨 아래에 내 채팅이 붙고, 스크린 리더에 보냈다고 알린다
  await chat.getByRole('textbox', { name: '채팅 쓰기' }).fill('양념은 몇 시간 재우나요?')
  await chat.getByRole('textbox', { name: '채팅 쓰기' }).press('Enter')
  await expect(list.locator('.chat-line').last()).toContainText('양념은 몇 시간 재우나요?')
  await expectAnnounced(page, '채팅을 보냈습니다.')
  await expect(chat.getByRole('textbox', { name: '채팅 쓰기' })).toHaveValue('')

  // 후원하기: 금액을 적고 메시지를 쓴 뒤 [구매 후 보내기] → 시연용 결제 화면에서 결제한다
  await chat.getByRole('button', { name: '후원하기' }).click()
  const donate = page.getByRole('dialog', { name: '집밥연구소에 후원하기' })
  await expect(donate).toBeVisible()
  await expect(donate.getByRole('textbox', { name: '금액' })).toHaveValue('5,000')
  await donate.getByRole('textbox', { name: '금액' }).fill('10000')
  await donate.getByRole('textbox', { name: '메시지(선택)' }).fill('항상 잘 보고 있어요')
  await donate.getByRole('button', { name: '구매 후 보내기' }).click()
  const pay = page.getByRole('dialog', { name: '결제' })
  await expect(pay).toContainText('실제로 돈이 나가지 않습니다')
  await pay.getByRole('button', { name: '10,000원 결제하기' }).click()
  await expect(pay).toBeHidden()

  // 채팅 목록에 후원이 금액과 함께 보이고, 결제되지 않았다는 안내가 나온다
  const gift = list.locator('.donation').last()
  await expect(gift).toContainText('10,000원 후원')
  await expect(gift).toContainText('항상 잘 보고 있어요')
  await expect(page.locator('.toast')).toContainText('10,000원을 후원했습니다. 시연이라 실제로 결제되지 않았습니다.')
})

test('라이브: 후원 창은 Esc로 닫히고 아무것도 보내지 않는다', async ({ signedIn: page }) => {
  await page.goto('/#/live/l1')
  const chat = page.getByRole('region', { name: '실시간 채팅' })
  const gifts = chat.getByRole('region', { name: '채팅 목록' }).locator('.donation')
  const before = await gifts.count()

  await chat.getByRole('button', { name: '후원하기' }).click()
  const donate = page.getByRole('dialog', { name: '집밥연구소에 후원하기' })
  await expect(donate).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(donate).toBeHidden()
  // 창을 닫으면 초점이 [후원하기] 버튼으로 돌아온다
  await expect(chat.getByRole('button', { name: '후원하기' })).toBeFocused()
  await expect(gifts).toHaveCount(before)
})

// 화면 낭독기로 후원하기(#193). 낭독기는 초점이 옮겨 가는 순간의 알림을 건너뛰므로, 알림이 나온 때와 그때의 초점을 적어 둔다.
type Told = { text: string; focus: string; after: number }
async function listen(page: Page) {
  await page.evaluate(() => {
    const told: Told[] = []
    let moved = 0
    document.addEventListener('focusin', () => { moved = performance.now() })
    new MutationObserver((changes) => {
      for (const { target } of changes) {
        const region = (target instanceof Element ? target : target.parentElement)?.closest('[role=status]')
        if (region?.textContent) told.push({ text: region.textContent, focus: document.activeElement?.textContent || document.activeElement?.ariaLabel || '', after: performance.now() - moved })
      }
    }).observe(document.body, { subtree: true, childList: true, characterData: true })
    Object.assign(window, { told })
  })
  return (text: string) => page.evaluate((text) => (window as unknown as { told: Told[] }).told.filter((one) => one.text.includes(text)), text)
}

test('후원 창: 같은 안내를 두 번 읽지 않고, 결제 화면은 시연용 안내부터 읽는다', async ({ signedIn: page }) => {
  await page.goto('/#/live/l1')
  const open = page.getByRole('button', { name: '후원하기' })
  await open.press('Enter')
  const donate = page.getByRole('dialog', { name: '집밥연구소에 후원하기' })
  const amount = donate.getByRole('textbox', { name: '금액' })
  await expect(amount).toBeFocused()
  await expect(donate).toHaveAccessibleDescription('후원은 채팅 맨 위에 2분 동안 고정됩니다.')
  await expect(amount).toHaveAccessibleDescription('')
  await expect(donate.getByRole('textbox', { name: '메시지(선택)' })).toHaveAccessibleDescription('메시지는 150자까지 쓸 수 있습니다.')

  // 결제 화면은 새 창이라 제목과 안내를 읽은 다음에 버튼을 읽는다
  await amount.press('Enter')
  const pay = page.getByRole('dialog', { name: '결제' })
  await expect(pay).toHaveAccessibleDescription('시연용 화면입니다. 실제로 돈이 나가지 않습니다.')
  await expect(pay.getByRole('button', { name: '5,000원 결제하기' })).toBeFocused()
  await expect(donate).toHaveCount(0)

  // [뒤로]는 쓰던 후원 창으로, Esc는 [후원하기]로 돌아간다. 두 번 오가도 같다
  await pay.getByRole('button', { name: '뒤로' }).press('Enter')
  await expect(amount).toBeFocused()
  await amount.fill('1000')
  await expect(amount).toHaveAccessibleDescription('2,000원부터 메시지를 쓸 수 있습니다.')
  await amount.press('Enter')
  await expect(pay.getByRole('button', { name: '1,000원 결제하기' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(open).toBeFocused()
  await open.press('Enter')
  await expect(amount).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(open).toBeFocused()
})

test('시각 지원의 후원 창: 보내기 전에 금액과 시연용 안내를 읽고, 보낸 결과를 한 번 알린다', async ({ signedIn: page }) => {
  await page.addInitScript(() => localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home' })))
  await page.goto('/#/live/l1')
  const told = await listen(page)
  const open = page.getByRole('button', { name: '후원하기' })
  await open.press('Enter')
  const donate = page.getByRole('dialog', { name: '후원하기' })
  await expect(donate).toHaveAccessibleDescription('1,000원 단위로, 한 번에 100,000원까지 보낼 수 있습니다.')
  await donate.getByRole('button', { name: '5,000원', exact: true }).press('Enter')
  await expect.poll(() => told('5,000원을 골랐습니다.')).toHaveLength(1)
  await donate.getByRole('button', { name: '메시지 건너뛰기' }).press('Enter')
  const check = '집밥연구소에 5,000원을 보냅니다. 시연용 화면입니다. 실제로 돈이 나가지 않습니다.'
  await expect.poll(() => told(check)).toHaveLength(1)
  expect((await told(check))[0].focus).toBe('3단계, 이대로 보낼까요?')
  await donate.getByRole('button', { name: '5,000원 보내기' }).press('Enter')
  await expect(open).toBeFocused()
  await expect.poll(() => told('5,000원을 후원했습니다.')).toHaveLength(1)
  const [result] = await told('5,000원을 후원했습니다.')
  expect(result.focus).toContain('후원하기')
  expect(result.after).toBeGreaterThan(400)
})

const LIVE = { live_id: 'r1', title: '시험 방송', description: '', channel: { id: 'c1', name: '집밥연구소' }, category: 'food', playback_url: '/none.m3u8', thumbnail_url: null, started_at: '2026-12-31T00:00:00Z', viewer_count: 3 }
for (const [name, status, answer, words] of [
  ['보냈을 때', 201, { id: 9, name: '예시 계정', text: '', amount: 5000, created_at: '2026-12-31T00:00:00Z' }, '5,000원을 후원했습니다. 시연이라 실제로 결제되지 않았습니다.'],
  ['방송이 끝나 보내지 못했을 때', 404, { error: { code: 'live_not_found' } }, '방송이 끝나 보내지 못했습니다.'],
  ['서버가 멈췄을 때', 500, {}, '후원이 됐는지 확인하지 못했습니다. 다시 보내기 전에 채팅을 확인해 주세요.'],
] as const) {
  test(`실제 방송의 후원: ${name} 초점이 돌아온 다음에 결과를 알린다`, async ({ signedIn: page }) => {
    await page.routeWebSocket('**/api/v1/lives/*/chat', (socket) => socket.send(JSON.stringify({ type: 'recent', items: [] })))
    await useServer(page, (route) => {
      const path = new URL(route.request().url()).pathname
      if (path.endsWith('/donations')) return route.fulfill({ status, json: answer })
      if (path.endsWith('/lives/r1')) return route.fulfill({ json: LIVE })
      if (path.endsWith('/lives')) return route.fulfill({ json: { items: [LIVE] } })
      return route.fulfill({ status: 404, json: {} })
    })
    await page.goto('/#/live/r1')
    const open = page.getByRole('button', { name: '후원하기' })
    await open.press('Enter')
    await page.getByRole('textbox', { name: '금액' }).press('Enter')
    const told = await listen(page)
    await page.getByRole('button', { name: '5,000원 결제하기' }).press('Enter')
    await expect(open).toBeFocused()
    await expect.poll(() => told(words)).toHaveLength(1)
    const [result] = await told(words)
    expect(result.focus).toContain('후원하기')
    expect(result.after).toBeGreaterThan(400)
  })
}
