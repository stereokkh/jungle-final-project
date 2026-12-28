import { test as base, expect, type Page } from '@playwright/test'

// 로그인한 시청자로 시작한다. 로그인하지 않으면 홈에 추천 영상이 없고 검색 안내만 나온다.
// 예시 모드의 예시 계정(data/session.ts의 SAMPLE_SESSION)을 브라우저에 미리 넣어 둔다.
export const test = base.extend<{ signedIn: Page }>({
  signedIn: async ({ page }, use) => {
    await page.addInitScript(() => {
      localStorage.setItem('audivia.session', JSON.stringify({ account: 'sample', name: '예시 계정' }))
    })
    await use(page)
  },
})

export { expect }

// 재생 위치 막대의 값(초). 영상이 흐르는지 볼 때 쓴다.
export async function playedSeconds(page: Page) {
  return Number(await page.getByRole('slider', { name: '재생 위치' }).inputValue())
}

// 일시정지 버튼이 보이고 재생 위치가 앞으로 가면 재생 중이다.
export async function expectPlaying(page: Page) {
  await expect(page.getByRole('button', { name: '일시정지', exact: true })).toBeVisible()
  const before = await playedSeconds(page)
  await expect.poll(() => playedSeconds(page), { timeout: 5_000 }).toBeGreaterThan(before)
}
