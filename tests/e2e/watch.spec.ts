import { expect, expectPlaying, test } from './fixtures'

// #84 첫 E2E: 홈 → 영상 선택 → 재생
// 같은 흐름을 마우스로 한 번, 키보드만으로 한 번 확인한다.

test.describe('홈에서 영상을 골라 재생한다', () => {
  test('마우스로', async ({ signedIn: page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1, name: '홈' })).toBeAttached()

    const card = page.locator('main a[href*="/watch/"]').first()
    await expect(card).toBeVisible()
    const title = (await card.textContent())?.trim() ?? ''
    await card.click()

    await expect(page).toHaveURL(/#\/watch\//)
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()

    // 카드를 누른 뒤라 바로 재생될 수 있다. 멈춰 있으면 재생 버튼을 누른다.
    // 마우스가 영상 밖에 있으면 조작 막대가 숨으므로, 먼저 영상 위에 올린다.
    await page.locator('section.player').hover()
    const play = page.getByRole('button', { name: '재생', exact: true })
    if (await play.isVisible()) await play.click()
    await expectPlaying(page)
  })

  test('키보드만으로', async ({ signedIn: page }) => {
    await page.goto('/')
    await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()

    // Tab만 눌러 첫 영상 카드까지 간다
    const href = await tabUntil(page, () => document.activeElement?.getAttribute('href')?.includes('/watch/') ?? false)
    await page.keyboard.press('Enter')

    await expect(page).toHaveURL((url) => url.href.endsWith(href))
    // 시청 화면에 오면 유튜브처럼 초점이 플레이어로 간다. 플레이어 이름에 영상 제목이 있어 화면 낭독기가 제목을 읽는다
    await expect(page.getByRole('region', { name: /^영상 플레이어, / })).toBeFocused()

    // Tab으로 재생 버튼까지 가서 Enter
    await tabUntil(page, () => ['재생', '일시정지'].includes(document.activeElement?.getAttribute('aria-label') ?? ''))
    const playing = await page.getByRole('button', { name: '일시정지', exact: true }).isVisible()
    if (!playing) await page.keyboard.press('Enter')
    await expectPlaying(page)

    // K 단축키로 멈추고 다시 재생한다
    await page.keyboard.press('k')
    await expect(page.getByRole('button', { name: '재생', exact: true })).toBeVisible()
    await page.keyboard.press('k')
    await expectPlaying(page)
  })
})

// 조건이 맞을 때까지 Tab을 누른다. 맞은 요소의 href를 돌려준다.
async function tabUntil(page: import('@playwright/test').Page, found: () => boolean, most = 80) {
  for (let i = 0; i < most; i++) {
    await page.keyboard.press('Tab')
    if (await page.evaluate(found)) return (await page.evaluate(() => document.activeElement?.getAttribute('href'))) ?? ''
  }
  throw new Error(`Tab을 ${most}번 눌러도 찾는 곳에 가지 못했습니다`)
}
