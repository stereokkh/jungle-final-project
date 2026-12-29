import { expect, expectAnnounced, test } from './fixtures'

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
