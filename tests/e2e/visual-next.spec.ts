import type { Page } from '@playwright/test'
import { expect, expectAnnounced, expectPlaying, test } from './fixtures'

// #363 시각 지원의 [다음 영상 자동재생]. 켠 사람에게만, 먼저 알리고, 취소할 수 있게 넘어간다.

const ENDED = '영상이 끝났습니다.'
const toggle = (page: Page) => page.getByRole('switch', { name: '다음 영상 자동재생' })
const waiting = (page: Page) => page.locator('.player').getByRole('group', { name: '다음 영상' })
const said = (page: Page, text: string) => page.evaluate((text) => (window as unknown as { said: string[] }).said.filter((one) => one.includes(text)).length, text)

test.beforeEach(async ({ signedIn: page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home', description: false }))
    const said: string[] = []
    Object.assign(window, { said })
    new MutationObserver((records) => {
      for (const { target, addedNodes } of records) if ((target as Element).closest?.('[data-announce]')) for (const node of addedNodes) said.push(node.textContent ?? '')
    }).observe(document, { childList: true, subtree: true })
  })
  await page.goto('/')
  await page.locator('main a[href*="/watch/k1"]').first().click()
  await expect(page.getByRole('heading', { level: 1, name: '처음 하는 김장, 순서대로' })).toBeFocused()
})

// 끝나기 바로 전으로 옮겨 재생한다. 초점은 재생 버튼에 남는다
async function playToEnd(page: Page) {
  const slider = page.getByRole('slider', { name: '재생 위치' })
  await slider.fill(String(Number(await slider.getAttribute('max')) - 1))
  await page.getByRole('button', { name: '재생', exact: true }).press('Enter')
}

test('처음에는 꺼져 있고, 끝나도 넘어가지 않는다', async ({ signedIn: page }) => {
  await expect(toggle(page)).toHaveAttribute('aria-checked', 'false')
  await expect(toggle(page)).toContainText('꺼짐')
  await page.getByRole('button', { name: '자막과 재생 설정' }).click()
  await expect(page.getByRole('switch', { name: '자동재생', exact: true })).toHaveCount(0) // 같은 스위치를 두 곳에 두지 않는다
  await page.keyboard.press('Escape')
  await playToEnd(page)
  await expect(page.getByRole('button', { name: '재생', exact: true })).toBeVisible()
  await page.waitForTimeout(1500)
  await expect(waiting(page)).toHaveCount(0)
})

test('켜면 다음 영상을 한 번만 알리고, 취소하면 그 자리에 머문다', async ({ signedIn: page }) => {
  await toggle(page).press('Enter')
  await expect(toggle(page)).toContainText('켜짐')
  await playToEnd(page)
  const cancel = waiting(page).getByRole('button', { name: '취소' })
  await expect(cancel).toBeFocused()
  await expect(cancel).toHaveAccessibleDescription(/^영상이 끝났습니다\. 20초 뒤에 다음 영상을 재생합니다\. .+ 취소하려면 Esc를 누르세요\.$/)
  await page.waitForTimeout(1000)
  expect(await said(page, ENDED)).toBe(0) // 초점이 간 버튼의 설명으로 읽었으므로 알림으로 또 보내지 않는다
  await page.keyboard.press('Escape')
  await expect(waiting(page)).toHaveCount(0)
  await expect(page.getByRole('button', { name: '재생', exact: true })).toBeFocused()
  await expectAnnounced(page, '다음 영상으로 넘어가지 않습니다.')
  await expect(page).toHaveURL(/#\/watch\/k1/)
})

test('다른 곳을 보고 있으면 초점을 옮기지 않고 알리며, 쓰던 글이 있으면 넘어가지 않는다', async ({ signedIn: page }) => {
  await toggle(page).click()
  await playToEnd(page)
  const other = page.getByRole('button', { name: '다음 영상으로 건너뛰기' })
  await other.focus()
  await expectAnnounced(page, ENDED)
  await expect(other).toBeFocused()
  expect(await said(page, ENDED)).toBe(1)
  await page.keyboard.press('Escape')
  await expect(waiting(page)).toHaveCount(0)
  await expect(other).toBeFocused()

  await page.locator('main .write input').first().fill('쓰던 댓글')
  await playToEnd(page)
  await expectAnnounced(page, /쓰던 글이 있어 다음 영상으로 넘어가지 않습니다/)
  await expect(waiting(page)).toHaveCount(0)
})

test('기다리는 동안 재생 위치를 앞으로 옮기거나 전체 화면을 끝내면 취소하고 한 번 알린다', async ({ signedIn: page }) => {
  const CANCELLED = '다음 영상으로 넘어가지 않습니다.'
  await toggle(page).click()
  await playToEnd(page)
  await expect(waiting(page)).toBeVisible()
  await page.getByRole('slider', { name: '재생 위치' }).fill('60')
  await expect(waiting(page)).toHaveCount(0)
  await expect.poll(() => said(page, CANCELLED)).toBe(1)

  // 전체 화면의 첫 Esc는 브라우저가 가져가 시험으로 누를 수 없다. 그 결과인 전체 화면 끝내기로 대신한다
  await page.locator('.player').getByRole('button', { name: /^전체 화면/ }).click()
  await expect.poll(() => page.evaluate(() => document.fullscreenElement !== null)).toBe(true)
  await playToEnd(page)
  await expect(waiting(page)).toBeVisible()
  await page.evaluate(() => document.exitFullscreen())
  await expect(waiting(page)).toHaveCount(0)
  await expect.poll(() => said(page, CANCELLED)).toBe(2)
  await page.waitForTimeout(700)
  expect(await said(page, CANCELLED)).toBe(2)
})

test('20초를 기다리거나 [지금 재생]을 누르면 다음 영상이 재생되고 제목으로 초점이 간다', async ({ signedIn: page }) => {
  test.setTimeout(60_000)
  await toggle(page).click()
  await playToEnd(page)
  await expect(waiting(page)).toBeVisible()
  const next = await waiting(page).locator('.up-next-title').innerText()
  await page.waitForTimeout(17_000)
  await expect(waiting(page)).toBeVisible()
  await expect(page.getByRole('heading', { level: 1, name: next })).toBeFocused({ timeout: 6_000 })
  await expectPlaying(page)

  // 켠 것은 다음 영상에도 이어진다
  await expect(toggle(page)).toHaveAttribute('aria-checked', 'true')
  await page.getByRole('button', { name: '일시정지', exact: true }).click()
  await playToEnd(page)
  const second = await waiting(page).locator('.up-next-title').innerText()
  await waiting(page).getByRole('button', { name: '지금 재생' }).press('Enter')
  await expect(page.getByRole('heading', { level: 1, name: second })).toBeFocused()
  await expectPlaying(page)
})
