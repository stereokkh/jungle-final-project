import { expect, expectAnnounced, expectPlaying, test } from './fixtures'

// #89 핵심 흐름 E2E 두 개
// ① 시각 지원: 시각 지원 켜기 → 마이크(말하거나 입력하기)로 검색 → 말로 재생 → 해설 듣기
// ② 청각 지원: 대사와 소리 자막 켜기 → 영상 선택 → 자막 종류 두 가지(대사와 소리, 대사만) 바꿔 보기
//
// 음성 인식은 아직 붙지 않아서(#78) 마이크 창은 할 말을 글로 받는다. 말했을 때와 똑같이 움직인다.
// 예시 영상의 해설은 260초, 293초, 311초에 나온다(data/sample.ts의 SCRIPT). 예시 계정은 이 영상을 5분 9초까지 봐서
// 그 자리부터 이어서 재생하므로, 2초 뒤인 311초의 해설이 나온다.

const DESCRIPTION = /진행자가 (냄비에 면을 넣습니다|팬을 살짝 기울입니다|달걀을 접시에 옮겨 담습니다)\./

test('시각 지원: 마이크로 검색하고 재생하면 해설이 나온다', async ({ signedIn: page }) => {
  await page.goto('/')
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()

  // 첫 바로가기로 시각 지원을 켠다. PC에서 처음 켜면 시작 화면을 한 번 묻는다.
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: '시각 지원 켜기' })).toBeFocused()
  await page.keyboard.press('Enter')
  const start = page.getByRole('dialog', { name: '어떤 화면으로 시작할까요?' })
  await expect(start).toBeVisible()
  await start.getByRole('button', { name: /홈으로 시작/ }).click()
  await expect(start).toBeHidden()
  await expect(page.getByRole('button', { name: /^시각 지원/, pressed: true })).toBeVisible()

  // Alt+M으로 마이크 창을 열고 찾을 말을 한다
  await say(page, '김장 영상 찾아 줘')
  await expect(page).toHaveURL(/#\/search\?q=/)
  await expect(page.locator('main a[href*="/watch/k1"]').first()).toBeAttached()

  // 검색 결과에서 「1번 재생」이라고 말한다
  await say(page, '1번 재생')
  await expect(page).toHaveURL(/#\/watch\/k1/)
  await expect(page.getByRole('heading', { level: 1, name: '처음 하는 김장, 순서대로' })).toBeVisible()

  // 말로 고른 영상은 바로 재생되고, 시각 지원을 켜면 해설도 켜진다
  await expectPlaying(page)
  await expectAnnounced(page, DESCRIPTION)
})

test('청각 지원: 자막 종류를 대사와 소리, 대사만으로 바꿔 본다', async ({ signedIn: page }) => {
  await page.goto('/')
  await page.getByRole('region', { name: '보기 지원' }).getByRole('button', { name: /대사와 소리 자막/ }).click()
  await expect(page.getByRole('button', { name: /대사와 소리 자막/, pressed: true })).toBeVisible()

  await page.locator('main a[href*="/watch/v1"]').first().click()
  await expect(page).toHaveURL(/#\/watch\/v1/)
  const captions = page.locator('.player .captions')

  // 대사와 소리: 288초에는 대사(진행자)와 효과음이 함께 나온다
  await expect(captions.locator('.speech')).toContainText('이제 불을 중불로 줄여 주세요.')
  await expect(captions.locator('.speech')).toContainText('진행자:')
  await expect(captions.locator('.sound')).toContainText('[기름 튀는 소리 · 지글지글]')

  // 대사만: 효과음과 말한 사람 이름이 빠지고 대사만 남는다
  await chooseCaptions(page, '대사만')
  await expect(captions.locator('.sound')).toHaveCount(0)
  await expect(captions.locator('.speech')).toHaveText('이제 불을 중불로 줄여 주세요.')

  // 다시 대사와 소리로 바꾸면 효과음이 돌아온다
  await chooseCaptions(page, '대사와 소리')
  await expect(captions.locator('.sound')).toContainText('[기름 튀는 소리 · 지글지글]')

  // 자막 종류는 이 영상을 보는 동안만 바뀐다. 홈의 보기 지원 줄에 저장된 설정은 그대로다(#153 완료 기준 2).
  await page.goto('/')
  await expect(page.getByRole('button', { name: /대사와 소리 자막/, pressed: true })).toBeVisible()
})

// 마이크 창(말하거나 입력하기)에 할 말을 넣고 실행한다
async function say(page: import('@playwright/test').Page, words: string) {
  await page.keyboard.press('Alt+KeyM')
  const mic = page.getByRole('dialog', { name: '말하거나 입력하기' })
  await expect(mic).toBeVisible()
  await mic.getByRole('textbox', { name: '할 말' }).fill(words)
  await mic.getByRole('textbox', { name: '할 말' }).press('Enter')
  await expect(mic).toBeHidden()
}

// 플레이어의 [자막과 재생 설정] → 자막 → 종류를 고른다
async function chooseCaptions(page: import('@playwright/test').Page, kind: '대사만' | '대사와 소리') {
  await page.locator('section.player').hover()
  await page.getByRole('button', { name: '자막과 재생 설정' }).click()
  await page.locator('.player-settings [data-view="captions"]').click()
  await page.getByRole('radio', { name: kind, exact: true }).check()
  await page.keyboard.press('Escape')
}
