import { expect, test } from './fixtures'

// #103 핵심 흐름 E2E: AI 실패와 오류 화면
// ① AI가 해설을 만들다 실패한 영상: [해설 다시 만들기]가 보이고, 누르면 다시 만들어 [AD] 버튼이 생긴다.
//    예시 모드에서는 6초 뒤에 다 만든 것처럼 흉내 낸다(data/making.ts). 서버의 실패 응답은 해설 API(#76)가 붙으면 따로 확인한다.
// ② 없는 영상 주소: 오류 화면이 나오고 홈으로 돌아갈 수 있다.

test('AI 실패: 해설을 만들지 못한 영상에서 다시 만들기', async ({ signedIn: page }) => {
  await page.goto('/')
  await page.locator('main a[href*="/watch/v6"]').first().click()
  await expect(page.getByRole('heading', { level: 1, name: '서울 야경 명소 5곳' })).toBeVisible()
  await page.locator('section.player').hover()

  // 해설이 없으므로 [AD] 대신 [해설 다시 만들기]가 보인다. 자막은 있으므로 [자막 CC]는 그대로다.
  const player = page.getByRole('region', { name: '영상 플레이어' })
  await expect(player.getByRole('button', { name: '화면 해설 AD, 장면을 말로 설명' })).toHaveCount(0)
  await expect(player.getByRole('button', { name: '자막 CC' })).toBeVisible()
  const remake = player.getByRole('button', { name: '해설 다시 만들기' })
  await expect(remake).toBeVisible()

  await remake.click()
  await expect(page.locator('.toast')).toContainText('AI가 해설을 만들기 시작했습니다.')
  await expect(player.getByRole('button', { name: '해설 만드는 중' })).toBeVisible()

  // 다 만들면 알려 주고, [AD] 버튼이 켜진 채로 생긴다
  await expect(page.locator('.toast')).toContainText('해설을 다 만들었습니다.', { timeout: 10_000 })
  await page.locator('section.player').hover()
  await expect(player.getByRole('button', { name: '화면 해설 AD, 장면을 말로 설명' })).toHaveAttribute('aria-pressed', 'true')
})

test('오류 화면: 없는 영상을 열면 안내하고 홈으로 돌아간다', async ({ signedIn: page }) => {
  await page.goto('/#/watch/no-such-video')
  const title = page.getByRole('heading', { level: 1, name: '영상을 찾을 수 없습니다' })
  await expect(title).toBeVisible()
  await expect(page.getByText('삭제되었거나 공개되지 않은 영상입니다.')).toBeVisible()

  await page.getByRole('link', { name: '홈으로 이동' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '홈' })).toBeAttached()
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
})

test('오류 화면: 없는 주소를 열면 안내한다', async ({ signedIn: page }) => {
  await page.goto('/#/no-such-page')
  await expect(page.getByRole('heading', { level: 1, name: '없는 화면' })).toBeVisible()
  await expect(page.getByRole('link', { name: '홈으로 이동' })).toBeVisible()
})
