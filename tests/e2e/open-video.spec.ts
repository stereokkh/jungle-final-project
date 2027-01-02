import { expect, expectPlaying, test } from './fixtures'
import type { Page } from '@playwright/test'

// #281 영상을 키보드나 화면 낭독기로 열면 멈춘 채로 열고, 마우스로 열면 바로 재생한다
// #332 영상 카드의 링크에 보이는 글자가 읽는 이름에 그대로 들어 있다(KWCAG 6.5.3)

const play = (page: Page) => page.getByRole('button', { name: '재생', exact: true })

// 1초 동안 지켜봐도 재생 위치가 처음 그대로인지 본다
async function expectWaiting(page: Page) {
  await expect(play(page)).toBeAttached()
  await page.waitForTimeout(1000)
  await expect(play(page)).toBeAttached()
  await expect(page.getByRole('button', { name: '일시정지', exact: true })).toHaveCount(0)
  await expect(page.locator('.player .spinner')).toHaveCount(0) // 불러오는 중으로 보이지 않는다
}

async function turnOnVisual(page: Page) {
  await page.addInitScript(() => {
    localStorage.setItem('audivia.support', JSON.stringify({ visual: true, description: true, start: 'home', textRaised: true, textSize: 2 }))
  })
}

test.describe('영상을 연 방법에 따라 재생을 시작한다', () => {
  test('마우스로 그림을 누르면 바로 재생한다', async ({ signedIn: page }) => {
    await page.goto('/#/watch/v1')
    // 그림 위는 카드 전체로 넓힌 제목 링크가 덮고 있다. 가려졌다고 기다리지 않게 그 자리를 그대로 누른다(force)
    await page.locator('.next-list .thumbnail').first().click({ position: { x: 20, y: 20 }, force: true })
    await expect(page).not.toHaveURL(/watch\/v1$/)
    await page.locator('section.player').hover()
    await expectPlaying(page)
  })

  for (const [name, path, card] of [
    ['홈 카드', '/', 'main .grid h3 a[href*="/watch/"]'],
    ['검색 결과', `/search?q=${encodeURIComponent('김장')}`, 'main .result h3 a[href*="/watch/"]'],
    ['다음 영상', '/watch/v1', '.next-list a[href*="/watch/"]'],
  ]) {
    test(`키보드로 열면 기다린다: ${name}`, async ({ signedIn: page }) => {
      await page.goto(`/#${path}`)
      const link = page.locator(card).first()
      const href = await link.getAttribute('href')
      await link.press('Enter')
      await expect(page).toHaveURL((url) => url.href.endsWith(href!))
      await expect(page.getByRole('region', { name: /^영상 플레이어, / })).toBeFocused()
      await expectWaiting(page)
      // K를 누르면 바로 재생한다
      await page.keyboard.press('k')
      await expectPlaying(page)
    })
  }

  test('화면 낭독기처럼 마우스 없이 누른 것도 기다린다', async ({ signedIn: page }) => {
    await page.goto('/')
    await page.locator('main .grid h3 a[href*="/watch/"]').first().evaluate((link: HTMLElement) => link.click())
    await expect(page).toHaveURL(/watch\//)
    await expectWaiting(page)
  })

  test('라이브도 키보드로 열면 기다린다', async ({ signedIn: page }) => {
    await page.goto('/#/live')
    await page.locator('main h3 a[href*="/live/"]').first().press('Enter')
    await expect(page).toHaveURL(/live\//)
    await expectWaiting(page)
  })

  test('키보드로 연 영상에서도 [다음 영상]은 이어서 재생한다', async ({ signedIn: page }) => {
    await page.goto('/')
    await page.locator('main .grid h3 a[href*="/watch/"]').first().press('Enter')
    await expect(page.getByRole('region', { name: /^영상 플레이어, / })).toBeFocused()
    const first = page.url()
    const label = (await page.locator('section.player').getAttribute('aria-label'))!
    await page.keyboard.press('k')
    await expectPlaying(page)
    await page.keyboard.press('Shift+N')
    await expect(page).not.toHaveURL(first)
    await expect(page.locator('section.player')).not.toHaveAttribute('aria-label', label) // 새 영상의 화면이 그려진 뒤에 잰다
    await expectPlaying(page)
  })
})

test.describe('카드 링크의 읽는 이름에 보이는 글자가 들어 있다', () => {
  for (const visual of [false, true]) {
    for (const path of ['/', `/search?q=${encodeURIComponent('김장')}`, '/watch/v1', '/live', '/live/l1', '/subscriptions', '/library', `/channel/${encodeURIComponent('집밥연구소')}`]) {
      test(`${visual ? '시각 지원' : '기본'} ${decodeURIComponent(path)}`, async ({ signedIn: page }) => {
        if (visual) await turnOnVisual(page)
        await page.goto(`/#${path}`)
        const links = page.locator('main a[aria-label]:is([href*="/watch/"], [href*="/live/"])')
        await expect(links.first()).toBeVisible()
        const names = await links.evaluateAll((all) => all.map((link) => ({ shown: (link as HTMLElement).innerText.trim(), name: link.getAttribute('aria-label')! })))
        const wrong = names.filter(({ shown, name }) => !name.replace(/[.,]/g, '').includes(shown.replace(/[.,]/g, '')))
        expect(wrong).toEqual([])
      })
    }
  }

  test('시각 지원의 카드는 번호, 제목, 채널, 길이를 한 번에 읽는다', async ({ signedIn: page }) => {
    await turnOnVisual(page)
    await page.goto('/')
    await expect(page.locator('.numbered a').first()).toHaveAccessibleName(/^1번\. .+, .+, (\d+분 \d+초|지금 라이브)(, 해설 완성)?\. /)
    // 카드 하나에 Tab은 카드와 [더보기]에만 멈춘다
    await expect(page.locator('.numbered > li').first().locator('a, button')).toHaveCount(2)
  })
})
