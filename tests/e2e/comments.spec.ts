import { expect, expectAnnounced, test } from './fixtures'

// #271 댓글 쓰기 → 답글 → 고치기 → 지우기. 예시 모드라서 이 브라우저에만 저장된다.
test('댓글을 쓰고, 답글을 달고, 고치고, 지운다', async ({ signedIn: page }) => {
  await page.goto('/')
  await page.locator('main a[href*="/watch/"]').first().click()
  const box = page.getByLabel('댓글 추가')
  await box.fill('내가 쓴 댓글')
  await page.getByRole('button', { name: '댓글', exact: true }).click()
  await expectAnnounced(page, '댓글을 올렸습니다.')
  await expect(box).toHaveValue('')

  const item = page.locator('.comments-list > li').first() // 방금 쓴 댓글은 맨 위에 있다
  await expect(item).toContainText('내가 쓴 댓글')
  await item.getByRole('button', { name: '좋아요 0개' }).click()
  await expect(item.getByRole('button', { name: '좋아요 1개' })).toHaveAttribute('aria-pressed', 'true')

  await item.getByRole('button', { name: '답글', exact: true }).click()
  await page.getByLabel('답글 추가').fill('내가 단 답글')
  await item.locator('form').getByRole('button', { name: '답글', exact: true }).click()
  await expect(item).toContainText('내가 단 답글')

  const menu = item.getByRole('button', { name: '나님의 댓글 더보기' }).first()
  await menu.click()
  await page.getByRole('button', { name: '수정' }).click()
  await page.getByLabel('댓글 수정').fill('고친 댓글')
  await page.getByRole('button', { name: '저장', exact: true }).click()
  await expect(item).toContainText('고친 댓글')
  await expect(item).toContainText('(수정됨)')

  await menu.click()
  await page.getByRole('button', { name: '삭제' }).click()
  await page.getByRole('dialog').getByRole('button', { name: '삭제', exact: true }).click()
  await expect(page.getByText('고친 댓글')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: /^댓글 \d+개$/ })).toBeFocused()
})

test('좋아요와 구독을 누르고 취소한다', async ({ signedIn: page }) => {
  await page.goto('/')
  await page.locator('main a[href*="/watch/"]').first().click()
  const like = page.getByRole('group', { name: '영상 평가' }).getByRole('button', { name: /^좋아요/ })
  await like.click()
  await expect(like).toHaveAttribute('aria-pressed', 'true')
  await like.click()
  await expect(like).toHaveAttribute('aria-pressed', 'false')

  await page.getByRole('button', { name: /^구독 중/ }).click()
  await page.getByRole('button', { name: '구독 취소' }).click()
  await page.getByRole('dialog').getByRole('button', { name: '구독 취소' }).click()
  await expectAnnounced(page, '구독을 취소했습니다.')
  await page.getByRole('button', { name: '구독', exact: true }).click()
  await expect(page.getByRole('button', { name: /^구독 중/ })).toBeVisible()
})
