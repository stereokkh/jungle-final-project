import { test as base, expect, type Page, type Route } from '@playwright/test'

// 로그인한 시청자로 시작한다. 로그인하지 않으면 홈에 추천 영상이 없고 검색 안내만 나온다.
// 예시 모드의 예시 계정(data/session.ts의 SAMPLE_SESSION)을 브라우저에 미리 넣어 둔다.
export const test = base.extend<{ signedIn: Page }>({
  signedIn: async ({ page }, use) => {
    await page.addInitScript(() => {
      localStorage.setItem('audivia.session', JSON.stringify({ account: 'sample', name: '예시 계정' }))
      // 컴퓨터에 한국어 음성이 있으면 테스트 중에 소리가 난다. 음성이 없는 것으로 두면 화면은 읽을 말을
      // 스크린 리더 알림 영역에 글로 쓰므로(a11y/speech.ts), 그 글로 해설과 안내를 확인할 수 있다.
      if (window.speechSynthesis) window.speechSynthesis.getVoices = () => []
    })
    await use(page)
  },
})

export { expect }

// 스크린 리더 알림 영역에 이 글이 나왔는지 본다. 알림 글은 5초 뒤에 지워진다(a11y/announce.tsx).
export async function expectAnnounced(page: Page, text: string | RegExp, timeout = 10_000) {
  await expect(page.locator('[data-announce] p', { hasText: text }).first()).toBeAttached({ timeout })
}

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

// 서버 주소를 넣어 예시 모드를 끄고, API의 답을 answer가 만든다. 실제 서버에는 요청하지 않는다.
export async function useServer(page: Page, answer: (route: Route) => Promise<void>) {
  await page.route('**/src/data/api.ts*', async (route) => {
    const response = await route.fetch()
    const code = await response.text()
    expect(code).toContain('import.meta.env.VITE_API_URL')
    await route.fulfill({ response, body: code.replace('import.meta.env.VITE_API_URL', '""') }) // 화면과 같은 주소
  })
  await page.route('**/api/v1/**', answer)
}
