import { expect, test } from './fixtures'

// 프로필 그림을 누르면 유튜브처럼 바로 아래에 붙는 계정 메뉴. 시각 지원에서도 자리는 같고 글자와 누르는 곳만 크다.
for (const [name, support, height, least] of [
  ['기본 화면', {}, 720, 40],
  ['시각 지원 화면', { visual: true, start: 'home', textSize: 2 }, 720, 52],
  ['시각 지원에서 글자를 아주 크게 하고 창이 낮을 때', { visual: true, start: 'home', textSize: 3 }, 560, 52],
] as const) {
  test(`${name}: 계정 메뉴가 프로필 아래에 붙고 키보드로 끝까지 갈 수 있다`, async ({ signedIn: page }) => {
    await page.setViewportSize({ width: 1280, height })
    await page.addInitScript((support) => {
      localStorage.setItem('audivia.session', JSON.stringify({ account: 'hanul2027', name: '한울하늘', token: 'test' }))
      localStorage.setItem('audivia.support', JSON.stringify(support))
    }, support)
    await page.goto('/')
    const profile = page.getByRole('button', { name: '한울하늘, 내 계정' })
    await profile.press('Enter')
    const menu = page.getByRole('dialog', { name: '한울하늘' })
    await expect(menu).toContainText('@hanul2027')
    const [button, box] = [await profile.boundingBox(), await menu.boundingBox()]
    expect(box!.y).toBeGreaterThanOrEqual(button!.y + button!.height - 1) // 프로필을 덮지 않는다
    expect(box!.y).toBeLessThan(button!.y + button!.height + 8)
    expect(Math.abs(box!.x + box!.width - (button!.x + button!.width))).toBeLessThan(8)
    expect(box!.y + box!.height).toBeLessThanOrEqual(height)

    // 유튜브의 순서. 눌러도 안 되는 항목은 두지 않는다
    const items = menu.locator('.account-menu > :is(a, button)')
    await expect(items).toHaveText(['로그아웃', '회원 탈퇴', '크리에이터 스튜디오', /^화면 색: /, '키보드 단축키', '설정'])
    for (const item of await items.all()) expect((await item.boundingBox())!.height).toBeGreaterThanOrEqual(least)

    await expect(menu.getByRole('link', { name: '내 채널 보기' })).toBeFocused()
    for (const item of await items.all()) {
      await page.keyboard.press('Tab')
      await expect(item).toBeFocused()
      await expect(item).toBeInViewport({ ratio: 0.9 })
    }
    await menu.getByRole('button', { name: /^화면 색/ }).press('Enter')
    await expect(menu.getByRole('button', { name: /계정 메뉴로 돌아가기/ })).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(menu.getByRole('button', { name: /^화면 색/ })).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(menu).toHaveCount(0)
    await expect(profile).toBeFocused()
  })
}

test('카카오 같은 회사 계정의 번호는 아이디로 보여 주지 않는다', async ({ signedIn: page }) => {
  await page.addInitScript(() => localStorage.setItem('audivia.session', JSON.stringify({ account: 'kakao:12345', name: '하나' })))
  await page.goto('/')
  await page.getByRole('button', { name: '하나, 내 계정' }).click()
  await expect(page.getByRole('dialog', { name: '하나' })).toBeVisible()
  await expect(page.getByText('12345')).toHaveCount(0)
})
