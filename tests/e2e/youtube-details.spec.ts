import { expect, test } from './fixtures'
import { type Page } from '@playwright/test'

// 일반 화면(시각 지원을 켜지 않은 화면)에서 유튜브처럼 움직여야 하는 작은 것들
const player = (page: Page) => page.locator('.player')
const watch = async (page: Page) => {
  await page.goto('/#/watch/k1')
  await expect(player(page)).toBeVisible()
}
// 영상 가운데. 플레이어의 빈 곳을 누를 때 쓴다
const middle = async (page: Page) => {
  const box = (await player(page).boundingBox())!
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

test('우클릭 메뉴에 유튜브와 같은 일곱 가지가 있고, 전문 통계가 된다', async ({ page }) => {
  await watch(page)
  const { x, y } = await middle(page)
  await page.mouse.click(x, y, { button: 'right' })
  await expect(page.locator('.player-menu [role^=menuitem]')).toHaveText(['연속 재생', '소형 플레이어', '동영상 URL 복사', '현재 시간에 동영상 URL 복사', '디버그 정보 복사', '재생 문제해결', '전문 통계'])
  await page.getByRole('menuitem', { name: '전문 통계' }).click()
  await expect(page.getByRole('region', { name: '전문 통계' })).toContainText('영상 번호')
  await page.getByRole('button', { name: '전문 통계 닫기' }).click()
  await expect(player(page)).toBeFocused()
})

test('붙여 넣은 화면(/embed)에는 플레이어만 나온다', async ({ page }) => {
  await page.goto('/#/embed/k1')
  await expect(player(page)).toBeVisible()
  await expect(page.locator('header, nav')).toHaveCount(0)
  await expect(page.getByRole('link', { name: /Audivia에서 보기/ })).toHaveAttribute('href', /#\/watch\/k1$/)
})

test('붙여 넣은 화면이 좁아도 다음 영상으로 전체 사이트를 열지 않는다', async ({ page }) => {
  await page.setViewportSize({ width: 560, height: 315 })
  await page.goto('/#/embed/k1')
  await expect(player(page)).toBeVisible()
  await expect(page.getByRole('button', { name: /^(이전|다음) 영상/ })).toHaveCount(0)
  await player(page).focus()
  await page.keyboard.press('Shift+N')
  await page.waitForTimeout(300)
  await expect(page).toHaveURL(/#\/embed\/k1$/)
})

test('카테고리를 골랐다가 바로 앞의 것으로 돌아가면 목록도 돌아온다', async ({ signedIn: page }) => {
  await page.goto('/')
  const cards = page.locator('main a[href*="/watch/"]')
  const chip = (name: string) => page.getByRole('group', { name: '골라 보기' }).getByRole('button', { name, exact: true })
  await expect(cards.first()).toBeVisible()
  const all = await cards.count()
  await chip('요리').click()
  await expect.poll(() => cards.count()).toBeLessThan(all)
  await chip('전체').click()
  await expect.poll(() => cards.count()).toBe(all)
  await expect(page.locator('.swap-out')).toHaveCount(0)
  // 바뀌는 도중에 돌아가도 같다
  await chip('요리').evaluate((button: HTMLElement) => button.click())
  await chip('전체').evaluate((button: HTMLElement) => button.click())
  await page.waitForTimeout(400)
  expect(await cards.count()).toBe(all)
  await expect(page.locator('.swap-out')).toHaveCount(0)
})

test('영상을 길게 누르는 동안 2배로 나오고, 떼면 원래 속도로 이어서 재생한다', async ({ page }) => {
  await watch(page)
  const { x, y } = await middle(page)
  await page.getByRole('button', { name: '재생', exact: true }).click()
  await page.mouse.move(x, y)
  await page.mouse.down()
  await expect(page.locator('.jump-bubble')).toHaveText('2배')
  await page.mouse.up()
  await expect(page.locator('.jump-bubble')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '일시정지', exact: true })).toBeVisible()
})

test('시간을 누르면 남은 시간으로 바뀐다', async ({ page }) => {
  await watch(page)
  const toggle = page.getByRole('button', { name: '남은 시간으로 보기' })
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.player-time')).toContainText('-')
})

test('다음 영상을 기다리는 동안 재생 위치를 앞으로 옮기면 넘어가지 않는다', async ({ page }) => {
  await watch(page)
  const slider = page.getByRole('slider', { name: '재생 위치' })
  await slider.fill(String(Number(await slider.getAttribute('max')) - 1))
  await page.getByRole('button', { name: '재생', exact: true }).press('Enter')
  const waiting = player(page).getByRole('group', { name: '다음 영상' })
  await expect(waiting).toBeVisible()
  await slider.fill('60')
  await expect(waiting).toHaveCount(0)
  await page.waitForTimeout(8500) // 기다리는 시간은 8초다
  await expect(page).toHaveURL(/#\/watch\/k1$/)
})

test('자동재생을 끄고 끝까지 보면 다시보기와 볼 만한 영상이 나온다', async ({ page }) => {
  await watch(page)
  await page.getByRole('switch', { name: '자동재생' }).click()
  await page.getByRole('button', { name: '재생', exact: true }).click()
  await page.getByRole('slider', { name: '재생 위치' }).press('End')
  await expect(page.getByRole('button', { name: '다시보기' })).toBeVisible()
  await expect(page.getByRole('list', { name: '다음에 볼 영상' }).getByRole('link')).toHaveCount(4)
  await page.getByRole('button', { name: '다시보기' }).click()
  await expect(page.getByRole('list', { name: '다음에 볼 영상' })).toHaveCount(0)
})

test('저장을 누르면 버튼 옆에서 재생목록을 고르고, 닫으면 버튼으로 돌아온다', async ({ signedIn: page }) => {
  await watch(page)
  await page.getByRole('button', { name: '재생목록에 저장' }).press('Enter')
  const box = page.getByRole('dialog', { name: '재생목록에 저장' }).getByRole('checkbox', { name: /나중에 볼 영상/ })
  await expect(box).toBeFocused()
  await page.keyboard.press('Space')
  await expect(box).toBeChecked()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: '재생목록에 저장됨' })).toBeFocused()
})

test('검색 필터는 창에서 고르고, 고르는 대로 목록이 바뀐다', async ({ page }) => {
  await page.goto('/#/search?q=김장')
  await page.getByRole('button', { name: /^필터/ }).click()
  const filters = page.getByRole('dialog', { name: '검색 필터' })
  await filters.getByRole('radio', { name: '3분 미만' }).check({ force: true })
  await expect(filters.getByRole('radio', { name: '3분 미만' })).toBeChecked()
  await filters.getByRole('button', { name: '결과 보기' }).click()
  await expect(page.getByRole('button', { name: /^필터\s*1/ })).toBeFocused()
})

test('움직임 줄이기를 켜면 창이 움직이지 않고 바로 닫힌다', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await watch(page)
  await page.getByRole('button', { name: '메뉴', exact: true }).click()
  await expect(page.locator('dialog.drawer')).toBeVisible()
  expect(await page.locator('dialog.drawer').evaluate((dialog) => dialog.getAnimations().length)).toBe(0)
  await page.keyboard.press('Escape')
  await expect(page.locator('.drawer, .leaving, .scrim-leaving')).toHaveCount(0)
})

test('약관과 안내의 목차를 누르면 그 제목으로 간다', async ({ page }) => {
  for (const [path, last] of [['terms', '제15조 (문의와 분쟁)'], ['privacy', '11. 방침이 바뀔 때'], ['accessibility', '불편한 점 알리기']]) {
    await page.goto(`/#/about/${path}`)
    await page.getByRole('navigation', { name: '목차' }).getByRole('button', { name: last }).click()
    await expect(page.getByRole('heading', { level: 2, name: last })).toBeFocused()
  }
})

test('휴대폰의 알림 설정에서 [설정]을 누르면 설정으로 돌아간다', async ({ signedIn: page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/#/settings/notifications')
  await page.getByRole('link', { name: '설정', exact: true }).click()
  await expect(page).toHaveURL(/#\/settings$/)
})

test('추천 영상을 따라 넘어간 뒤 소형 플레이어로 줄이면, 앞 영상이 아니라 보던 목록으로 돌아가며 이어진다', async ({ signedIn: page }) => {
  await page.goto('/#/search?q=김장')
  await page.locator('main a[href*="/watch/"]').first().click()
  await expect(page).toHaveURL(/watch\//)
  const heading = page.getByRole('heading', { level: 1 })
  const player = page.getByRole('region', { name: /^영상 플레이어, / })
  await expect(player).toBeVisible()
  const first = await heading.textContent()
  await page.locator('.next-list a[href*="/watch/"]').first().click()
  await expect(heading).not.toHaveText(first!) // 주소가 먼저 바뀌므로 화면까지 바뀐 뒤에 누른다
  const title = await heading.textContent()
  await expect(player).toHaveAccessibleName(`영상 플레이어, ${title}`)
  await player.focus()
  await page.keyboard.press('i')
  await expect(page).toHaveURL(/search\?q=/)
  await expect(page.getByRole('region', { name: '소형 플레이어' })).toContainText(title!)
})
