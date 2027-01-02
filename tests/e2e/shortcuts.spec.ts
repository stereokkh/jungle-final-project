import type { Page } from '@playwright/test'
import { expect, expectAnnounced, playedSeconds, test } from './fixtures'

// 단축키를 바꾸고, 끄고, 되돌리는 설정(#262)

const row = (page: Page, name: string) => page.locator('.setting', { has: page.getByRole('button', { name: `${name} 단축키 바꾸기` }) })
const nowKey = (page: Page, name: string) => row(page, name).locator('.shortcut-now')

async function change(page: Page, name: string, key: string) {
  await page.getByRole('button', { name: `${name} 단축키 바꾸기` }).click()
  await expect(page.getByRole('textbox', { name: '새 키를 누르세요' })).toBeFocused()
  await page.keyboard.press(key)
  await page.keyboard.press('Enter')
}

test('마이크 단축키를 바꾸면 새 키로만 열리고, 새로 고쳐도 남고, 목록과 안내에도 나온다', async ({ signedIn: page }) => {
  await page.goto('/#/settings/shortcuts')
  await change(page, '마이크', 'Alt+k')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(nowKey(page, '마이크')).toContainText('Alt+K')
  await expect(page.getByRole('button', { name: '마이크 단축키 바꾸기' })).toBeFocused()

  await page.reload()
  await expect(nowKey(page, '마이크')).toContainText('Alt+K')
  await page.keyboard.press('Alt+m')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.keyboard.press('Alt+k')
  await expect(page.locator('dialog[open]')).toHaveCount(1)
  await page.keyboard.press('Escape')

  await page.goto('/#/about/accessibility')
  await expect(page.getByRole('row', { name: /마이크 열기/ })).toContainText('Alt+K')
  await page.getByRole('button', { name: /, 내 계정$/ }).click()
  await page.getByRole('button', { name: '키보드 단축키' }).click()
  const list = page.getByRole('dialog', { name: '키보드 단축키' })
  await expect(list.locator('dl > div', { hasText: /^마이크/ })).toContainText('Alt+K')
  await list.getByRole('link', { name: '단축키 바꾸기' }).click()
  await expect(page).toHaveURL(/settings\/shortcuts/)
})

test('쓸 수 없는 키는 까닭을 알리고 저장하지 않는다', async ({ page }) => {
  await page.goto('/#/settings/shortcuts')
  await page.getByRole('button', { name: '마이크 단축키 바꾸기' }).click()
  const dialog = page.getByRole('dialog', { name: '마이크 단축키 바꾸기' })
  for (const [key, why] of [
    ['k', '글을 쓸 때도 눌립니다'], ['Shift+k', '글을 쓸 때도 눌립니다'], ['Control+Shift+k', '브라우저가 쓰는 키와'], ['Alt+d', '브라우저가 쓰는 키와'],
    ['Control+Alt+k', '화면 낭독기가 쓰는 키와'], ['F4', '이 키는 단축키로'],
  ]) {
    await page.keyboard.press(key)
    await expect(dialog.locator('.field-error')).toContainText(why)
  }
  await expectAnnounced(page, '이 키는 단축키로 쓸 수 없습니다')
  await page.keyboard.press('Enter')
  await expect(dialog).toBeVisible()
  // 기본값을 다시 누르는 것은 된다
  await page.keyboard.press('Alt+m')
  await expect(dialog.locator('.field-error')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(nowKey(page, '마이크')).toContainText('Alt+M')
})

test('플레이어의 키를 바꾸고 끄면 버튼 이름표와 동작이 따라간다', async ({ signedIn: page }) => {
  await page.goto('/#/settings/shortcuts')
  await change(page, '음소거', 'Shift+s')
  await page.getByRole('button', { name: '영화관 모드, 기본 보기 단축키 끄기' }).click()
  await expect(nowKey(page, '영화관 모드, 기본 보기')).toHaveText('꺼 둠')
  await page.getByRole('button', { name: '영상의 0~90% 위치로 단축키 끄기' }).click()

  await page.goto('/#/watch/k1')
  const player = page.getByRole('region', { name: /^영상 플레이어, / })
  const mute = page.getByRole('button', { name: '음소거', exact: true })
  await player.focus()
  await expect(mute.locator('.tip')).toHaveAttribute('data-key', 'Shift+S')
  await expect(page.getByRole('button', { name: '영화관 모드' }).locator('.tip')).not.toHaveAttribute('data-key')
  await page.keyboard.press('m')
  await expect(mute).toHaveAttribute('aria-pressed', 'false')
  // 한글을 쓰는 상태에서는 다른 글자가 들어온다
  await player.dispatchEvent('keydown', { key: 'ㄴ', code: 'KeyS', shiftKey: true, bubbles: true })
  await expect(mute).toHaveAttribute('aria-pressed', 'true')
  const before = await playedSeconds(page)
  await page.keyboard.press('t')
  await page.keyboard.press('9')
  await expect(page.getByRole('button', { name: '영화관 모드' })).toBeAttached()
  expect(await playedSeconds(page) - before).toBeLessThan(10)
})

test('해설도 단축키로 켜고 끄고, 다른 키로 바꿀 수 있다', async ({ signedIn: page }) => {
  const described = page.getByRole('button', { name: '화면 해설 AD, 장면을 말로 설명' })
  const player = page.getByRole('region', { name: /^영상 플레이어, / })
  await page.goto('/#/watch/k1')
  await expect(described.locator('.tip')).toHaveAttribute('data-key', 'D')
  const first = await described.getAttribute('aria-pressed')
  const other = first === 'true' ? 'false' : 'true'
  await player.focus()
  await page.keyboard.press('d')
  await expect(described).toHaveAttribute('aria-pressed', other)

  await page.goto('/#/settings/shortcuts')
  await change(page, '해설 켜기, 끄기', 'Shift+d')
  await page.goto('/#/watch/k1')
  await expect(described.locator('.tip')).toHaveAttribute('data-key', 'Shift+D')
  const now = await described.getAttribute('aria-pressed')
  await player.focus()
  await page.keyboard.press('d')
  await expect(described).toHaveAttribute('aria-pressed', now!)
  await page.keyboard.press('Shift+d')
  await expect(described).toHaveAttribute('aria-pressed', now === 'true' ? 'false' : 'true')
})

test('플레이어의 키는 글자 하나로도 바꾸고, 글을 쓰는 중에는 듣지 않는다', async ({ signedIn: page }) => {
  await page.goto('/#/settings/shortcuts')
  await page.getByRole('button', { name: '음소거 단축키 바꾸기' }).click()
  const dialog = page.getByRole('dialog', { name: '음소거 단축키 바꾸기' })
  for (const [key, why] of [['ArrowUp', '5초 이동과 음량에 쓰는 키'], ['Home', '이 키는 단축키로']]) {
    await page.keyboard.press(key)
    await expect(dialog.locator('.field-error')).toContainText(why)
  }
  // 한글을 쓰는 상태에서 눌러도 같은 자리의 글자로 받는다
  await page.getByRole('textbox', { name: '새 키를 누르세요' }).dispatchEvent('keydown', { key: 'ㄴ', code: 'KeyS', bubbles: true })
  await expect(dialog.locator('.field-error')).toHaveCount(0)
  await page.keyboard.press('Enter')
  await expect(nowKey(page, '음소거')).toHaveText(/^S/)

  await page.goto('/#/watch/k1')
  const player = page.getByRole('region', { name: /^영상 플레이어, / })
  const mute = page.getByRole('button', { name: '음소거', exact: true })
  await expect(mute.locator('.tip')).toHaveAttribute('data-key', 'S')
  await page.getByRole('combobox', { name: /검색/ }).first().focus()
  await page.keyboard.press('s')
  await expect(mute).toHaveAttribute('aria-pressed', 'false')
  await player.focus()
  await page.keyboard.press('m')
  await expect(mute).toHaveAttribute('aria-pressed', 'false')
  await page.keyboard.press('s')
  await expect(mute).toHaveAttribute('aria-pressed', 'true')
  const before = await playedSeconds(page)
  await page.keyboard.press('9')
  expect(await playedSeconds(page) - before).toBeGreaterThan(60)
})

test('다른 기능이 쓰는 키를 누르면 바꿀지 묻고, 바꾸면 그 기능의 단축키는 비운다', async ({ signedIn: page }) => {
  await page.goto('/#/settings/shortcuts')
  await page.getByRole('button', { name: '10초 뒤로 단축키 바꾸기' }).click()
  const dialog = page.getByRole('dialog', { name: '10초 뒤로 단축키 바꾸기' })
  await page.keyboard.press('l')
  await expect(dialog.locator('.new-key-note')).toHaveText('지금 [10초 앞으로]에서 쓰는 키입니다. 바꾸면 [10초 앞으로]의 단축키는 비워집니다. 바꿀까요?')
  await expectAnnounced(page, 'L. 지금 [10초 앞으로]에서 쓰는 키입니다.')
  // 겹치지 않는 키를 누르면 묻지 않는다
  await page.keyboard.press('s')
  await expect(dialog.getByRole('button', { name: '저장' })).toBeVisible()
  await page.keyboard.press('l')
  await dialog.getByRole('button', { name: '취소' }).click()
  await expect(nowKey(page, '10초 뒤로')).toHaveText(/^J/)

  await page.getByRole('button', { name: '10초 뒤로 단축키 바꾸기' }).click()
  await page.keyboard.press('l')
  await dialog.getByRole('button', { name: '바꾸기' }).click()
  await expect(nowKey(page, '10초 뒤로')).toHaveText(/^L/)
  await expect(nowKey(page, '10초 앞으로')).toHaveText('없음')
  await expect(page.getByRole('button', { name: /^10초 앞으로 단축키 (끄기|켜기)$/ })).toHaveCount(0)
  await expect(page.locator('.toast')).toContainText('[10초 앞으로]의 단축키는 비웠습니다.')
  await page.getByRole('button', { name: '실행취소' }).click()
  await expect(nowKey(page, '10초 뒤로')).toHaveText(/^J/)
  await expect(nowKey(page, '10초 앞으로')).toHaveText(/^L/)

  // 다시 바꾸고 새로 고쳐도 남는다. 플레이어에서는 새 키만 듣는다
  await change(page, '10초 뒤로', 'l')
  await page.reload()
  await expect(nowKey(page, '10초 앞으로')).toHaveText('없음')
  await page.goto('/#/watch/k1')
  await page.getByRole('region', { name: /^영상 플레이어, / }).focus()
  await page.keyboard.press('5')
  const before = await playedSeconds(page)
  await page.keyboard.press('j')
  expect(await playedSeconds(page) - before).toBeGreaterThan(-2)
  await page.keyboard.press('l')
  expect(await playedSeconds(page) - before).toBeLessThan(-4)

  // 숫자는 열 개를 함께 쓰므로 모두 꺼진다
  await page.goto('/#/settings/shortcuts')
  await page.getByRole('button', { name: '음소거 단축키 바꾸기' }).click()
  await page.keyboard.press('5')
  await expect(page.locator('.new-key-note')).toContainText('[영상의 0~90% 위치로]에 쓰는 숫자 키가 모두 꺼집니다')
  await page.keyboard.press('Enter')
  await expect(nowKey(page, '음소거')).toHaveText(/^5/)
  await expect(page.locator('.setting', { hasText: '영상의 0~90% 위치로' }).locator('.shortcut-now')).toHaveText('꺼 둠')
})

test('숫자 키를 끄면 다른 기능에 줄 수 있고, 다시 켤 때 겹치면 알린다', async ({ page }) => {
  await page.goto('/#/settings/shortcuts')
  await page.getByRole('button', { name: '영상의 0~90% 위치로 단축키 끄기' }).click()
  await change(page, '전체 화면', '5')
  await expect(nowKey(page, '전체 화면')).toHaveText(/^5/)
  await page.getByRole('button', { name: '영상의 0~90% 위치로 단축키 켜기' }).click()
  await expect(page.locator('.toast')).toContainText('지금 [전체 화면]에서 쓰는 키입니다(5)')
})

test('마이크는 글자가 찍히지 않는 F2 하나로도 바꿀 수 있고, 검색창에 글을 쓰다가도 열린다', async ({ page }) => {
  await page.goto('/#/settings/shortcuts')
  await change(page, '마이크', 'F2')
  await expect(nowKey(page, '마이크')).toContainText('F2')
  await page.getByRole('combobox', { name: /검색/ }).first().focus()
  await page.keyboard.press('F2')
  await expect(page.locator('dialog[open]')).toHaveCount(1)
})

test('챕터를 넘기는 키도 바꿀 수 있고, 소형 플레이어도 바꾼 키를 쓴다', async ({ signedIn: page }) => {
  // 예시 영상의 설명에 챕터를 넣는다
  await page.route('**/src/data/sample.ts*', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, body: (await response.text()).replace("description: '재료", "description: '0:00 준비\\n2:00 손질\\n4:00 마무리\\n재료").replace('description: "재료', 'description: "0:00 준비\\n2:00 손질\\n4:00 마무리\\n재료') })
  })
  await page.goto('/#/settings/shortcuts')
  await change(page, '다음 챕터', 'Alt+.')
  await change(page, '재생, 일시정지', 'Alt+p')
  await page.goto('/#/watch/k1')
  await page.getByRole('region', { name: /^영상 플레이어, / }).focus()
  await page.keyboard.press('Home')
  await page.keyboard.press('Control+ArrowRight')
  expect(await playedSeconds(page)).toBeLessThan(10)
  await page.keyboard.press('Alt+.')
  expect(await playedSeconds(page)).toBeGreaterThanOrEqual(120)
  await page.keyboard.press('Control+ArrowLeft')
  expect(await playedSeconds(page)).toBeLessThan(10)

  await page.keyboard.press('i')
  const small = page.getByRole('region', { name: '소형 플레이어' })
  await expect(small).toBeVisible()
  const play = small.getByRole('button', { name: /^(재생|일시정지)$/ })
  await play.focus()
  const name = await play.getAttribute('aria-label')
  await page.keyboard.press('k')
  await expect(play).toHaveAttribute('aria-label', name!)
  await page.keyboard.press('Alt+p')
  await expect(play).not.toHaveAttribute('aria-label', name!)
})

test('바꾸거나 끈 단축키를 되돌리고, 그 사이 다른 기능에 준 키면 먼저 알린다', async ({ page }) => {
  await page.goto('/#/settings/shortcuts')
  await change(page, '다음 영상', 'Alt+n')
  await change(page, '이전 영상', 'Shift+n')
  await expect(nowKey(page, '이전 영상')).toContainText('Shift+N')

  // 묻는 창에서 취소하면 그대로다
  await page.getByRole('button', { name: '다음 영상 단축키 기본값으로' }).click()
  const dialog = page.getByRole('dialog', { name: '다음 영상 단축키 바꾸기' })
  await expect(dialog).toHaveAccessibleDescription(/지금 \[이전 영상\]에서 쓰는 키입니다.*바꿀까요\?/)
  await dialog.getByRole('button', { name: '취소' }).click()
  await expect(nowKey(page, '다음 영상')).toContainText('Alt+N')
  await expect(page.getByRole('button', { name: '다음 영상 단축키 바꾸기' })).toBeFocused()

  await page.getByRole('button', { name: '다음 영상 단축키 기본값으로' }).click()
  await dialog.getByRole('button', { name: '바꾸기' }).click()
  await expect(nowKey(page, '다음 영상')).toContainText('Shift+N')
  await expect(nowKey(page, '이전 영상')).toHaveText('없음')
  await page.getByRole('button', { name: '이전 영상 단축키 기본값으로' }).click()
  await expect(nowKey(page, '이전 영상')).toContainText('Shift+P')
  await expect(page.getByRole('button', { name: '이전 영상 단축키 바꾸기' })).toBeFocused()

  // 꺼 둔 사이 그 키를 다른 기능에 주었으면 켤 때도 묻는다
  await page.getByRole('button', { name: '전체 화면 단축키 끄기' }).click()
  await change(page, '자막 켜기, 끄기', 'f')
  await page.getByRole('button', { name: '전체 화면 단축키 켜기' }).click()
  await page.getByRole('dialog', { name: '전체 화면 단축키 바꾸기' }).getByRole('button', { name: '바꾸기' }).click()
  await expect(nowKey(page, '전체 화면')).toHaveText(/^F/)
  await expect(nowKey(page, '자막 켜기, 끄기')).toHaveText('없음')

  await page.getByRole('button', { name: '마이크 단축키 끄기' }).click()
  await page.keyboard.press('Alt+m')
  await expect(page.locator('dialog[open]')).toHaveCount(0)
  await page.getByRole('button', { name: '모두 기본값으로' }).click()
  await expect(nowKey(page, '마이크')).toContainText('Alt+M')
  await page.getByRole('button', { name: '실행취소' }).click()
  await expect(nowKey(page, '마이크')).toHaveText('꺼 둠')
})

test('스튜디오의 방송 단축키도 바꾸고 되돌린다', async ({ page }) => {
  await page.goto('/#/studio/live/settings')
  const key = page.locator('.st-shortcuts > div', { hasText: '채팅 듣기' }).locator('b')
  await change(page, '채팅 듣기', 'Alt+j')
  await expect(key).toContainText('Alt+J')

  await page.goto('/#/studio/live/on')
  await page.getByRole('button', { name: '접근성 창 열기' }).click()
  for (const name of [/^시각 지원/, /^단축키/]) await page.locator('dialog').getByRole('switch', { name }).click()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: '듣기 켜기' })).toHaveAttribute('aria-keyshortcuts', 'Alt+J')
  await page.keyboard.press('Alt+4')
  await expect(page.getByText(/^채팅 듣기: 꺼짐/)).toBeVisible()
  await page.keyboard.press('Alt+j')
  await expect(page.getByText(/^채팅 듣기: 켜짐/)).toBeVisible()

  await page.goto('/#/studio/live/settings')
  await page.getByRole('button', { name: '모두 기본값으로' }).click()
  await expect(key).toContainText('Alt+4')
})
