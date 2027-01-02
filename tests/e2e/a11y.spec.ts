import { expect, test } from './fixtures'
import { expectNoViolations } from './a11y'
import type { Page } from '@playwright/test'

// #98 접근성 1차 점검: docs/a11y-rules.md 기준
// ① 자동 검사: #163의 9개 화면과 열린 메뉴·창에서 WCAG 2.2 AA 오류 0개 (기본 화면, 시각 지원 화면)
// ② 키보드: Tab, Enter, Esc만으로 첫 바로가기 → 본문 → 화면의 주요 기능까지 가고, 초점이 늘 보이는지
// 오류가 나와도 고치지 않고 결과만 남긴다. 결과는 실행 끝의 [a11y] 줄과 보고서(npx playwright show-report)에 나온다.

// 화면 이름, 주소, 키보드로 닿아야 하는 주요 기능(CSS 선택자, main 안)
const SCREENS: { name: string; path: string; target: string; what: string }[] = [
  { name: '홈', path: '/', target: 'a[href*="/watch/"]', what: '영상 카드' },
  { name: '검색', path: `/search?q=${encodeURIComponent('김장')}`, target: 'a[href*="/watch/"]', what: '검색 결과 영상' },
  { name: '시청', path: '/watch/v1', target: 'button[aria-label="재생"], button[aria-label="일시정지"]', what: '재생 버튼' },
  { name: '라이브', path: '/live/l1', target: 'input[aria-label="채팅 쓰기"]', what: '채팅 쓰기' },
  { name: '구독', path: '/subscriptions', target: 'a[href*="/channel/"], a[href*="/watch/"]', what: '구독 채널이나 영상' },
  { name: '내 페이지', path: '/library', target: 'a[href*="/watch/"], a[href*="/library/"]', what: '시청 기록이나 목록' },
  { name: '채널', path: `/channel/${encodeURIComponent('집밥연구소')}`, target: 'a[href*="/watch/"]', what: '채널의 영상' },
  { name: '설정', path: '/settings', target: 'input, button[role="switch"]', what: '설정 고르기' },
  { name: '알림 설정', path: '/settings/notifications', target: 'input, button[role="switch"]', what: '알림 고르기' },
]

// 시각 지원을 켠 상태로 연다. 처음 켤 때 묻는 시작 화면은 '홈'으로 이미 고른 것으로 둔다.
async function turnOnVisual(page: Page) {
  await page.addInitScript(() => {
    localStorage.setItem('audivia.support', JSON.stringify({ visual: true, description: true, start: 'home', textRaised: true, textSize: 2 }))
  })
}

async function open(page: Page, path: string) {
  await page.goto(`/#${path}`)
  await expect(page.locator('h1').first()).toBeAttached()
  await page.waitForTimeout(500) // 카드와 그림이 자리를 잡을 때까지
}

for (const visual of [false, true]) {
  const mode = visual ? '시각 지원' : '기본'

  test.describe(`${mode} 화면`, () => {
    test.beforeEach(async ({ signedIn: page }) => { if (visual) await turnOnVisual(page) })

    for (const screen of SCREENS) {
      test(`자동 검사: ${screen.name}`, async ({ signedIn: page }, testInfo) => {
        await open(page, screen.path)
        await expectNoViolations(page, testInfo, `${mode} ${screen.name}`)
      })

      test(`키보드: ${screen.name}`, async ({ signedIn: page }) => {
        await open(page, screen.path)
        // 첫 Tab은 접근성 바로가기, 두 번째는 본문 바로가기(docs/a11y-rules.md 4장)
        await page.keyboard.press('Tab')
        const first = await focusedName(page)
        expect(['시각 지원 켜기', '접근성 설정 바로가기'], `첫 Tab: ${first}`).toContain(first)
        await page.keyboard.press('Tab')
        expect(await focusedName(page)).toBe('본문 바로가기')
        await page.keyboard.press('Enter')
        expect(await page.evaluate(() => !!document.activeElement?.closest('main')), '본문 바로가기 뒤 초점이 본문에 있음').toBe(true)

        // 본문 안에서 Tab만으로 주요 기능에 닿는다. 지나는 곳마다 초점이 보여야 한다.
        for (let i = 0; i < 60; i++) {
          await page.keyboard.press('Tab')
          // 음량 막대처럼 초점을 받으면 펼쳐지는 것이 있어서, 안 보이면 펼쳐질 시간을 한 번 더 준다
          let state = await focusState(page)
          if (!state.lost && !state.visible) { await page.waitForTimeout(400); state = await focusState(page) }
          expect.soft(state.lost, `${screen.name}: ${i + 1}번째 Tab에서 초점이 사라짐`).toBe(false)
          expect.soft(state.visible, `${screen.name}: 초점이 보이지 않음 (${state.name})`).toBe(true)
          if (await page.evaluate((target) => !!document.activeElement?.closest('main') && document.activeElement.matches(target), screen.target)) return
        }
        throw new Error(`${screen.name}: Tab 60번 안에 ${screen.what}에 닿지 못했습니다`)
      })
    }
  })
}

// 메뉴와 창을 연 상태. 자동 검사는 열린 창 안만 보고, 키보드는 Enter로 열고 Esc로 닫으면 초점이 연 버튼으로 돌아오는지 본다.
const OPENED: { name: string; path: string; opener: string }[] = [
  { name: '만들기 메뉴', path: '/', opener: '만들기' },
  { name: '알림 창', path: '/', opener: '알림' },
  { name: '내 계정 메뉴', path: '/', opener: '나, 내 계정' },
  { name: '접근성 빠른 설정', path: '/watch/v1', opener: '접근성' },
  { name: '플레이어 설정', path: '/watch/v1', opener: '자막과 재생 설정' },
  { name: '후원 창', path: '/live/l1', opener: '후원하기' },
]

for (const visual of [false, true]) {
  const mode = visual ? '시각 지원' : '기본'
  test.describe(`${mode} 화면의 메뉴와 창`, () => {
    test.beforeEach(async ({ signedIn: page }) => { if (visual) await turnOnVisual(page) })

    for (const item of OPENED) {
      test(`${item.name}: 자동 검사와 키보드`, async ({ signedIn: page }, testInfo) => {
        await open(page, item.path)
        const opener = page.getByRole('button', { name: new RegExp(`^${item.opener}`) }).first()
        await opener.focus()
        await page.keyboard.press('Enter')
        const panel = page.locator('dialog[open], .player-settings').first()
        await expect(panel, `${item.name}이 Enter로 열림`).toBeVisible()
        await page.waitForTimeout(300)
        expect(await page.evaluate(() => !!document.activeElement?.closest('dialog[open], .player-settings')), `${item.name}: 열면 초점이 안으로 들어감`).toBe(true)
        await expectNoViolations(page, testInfo, `${mode} ${item.name}`, 'dialog[open], .player-settings')
        await page.keyboard.press('Escape')
        await expect(panel, `${item.name}이 Esc로 닫힘`).toBeHidden()
        await expect(opener, `${item.name}: 닫으면 초점이 연 버튼으로 돌아옴`).toBeFocused()
      })
    }
  })
}

// 초점이 어디에 있고, 초점 표시가 화면에 그려지는지 본다.
// :focus-visible인지만 보면 CSS로 테두리를 없애도 통과한다. 그래서 초점을 잠깐 뺐을 때와 비교해, 초점 때문에 생긴 테두리나 그림자가 있는지 확인한다.
async function focusState(page: Page) {
  return page.evaluate(() => {
    const element = document.activeElement as HTMLElement | null
    if (!element || element === document.body) return { lost: true, visible: false, name: '' }
    const name = (element.getAttribute('aria-label') || element.textContent || element.tagName).trim().slice(0, 30)
    const box = element.getBoundingClientRect()
    if (!element.matches(':focus-visible') || box.width === 0 || box.height === 0) return { lost: false, visible: false, name }

    // 표시는 요소 자신이나 ::before·::after(영상 카드), 또는 감싼 칸(검색창, 고르는 칸)에 그려진다
    const places: [Element, string?][] = [[element], [element, '::before'], [element, '::after']]
    for (let parent = element.parentElement, i = 0; parent && i < 3; parent = parent.parentElement, i++) places.push([parent])
    const clear = (color: string) => color === 'transparent' || /^rgba\(.*, 0\)$/.test(color)
    const look = () => places.map(([target, pseudo]) => {
      const style = getComputedStyle(target, pseudo)
      if (pseudo && style.content === 'none') return ['', '', '']
      const line = (kind: string, width: string, color: string) => (kind === 'none' || parseFloat(width) === 0 || clear(color) ? '' : `${kind} ${width} ${color}`)
      return [
        line(style.outlineStyle, style.outlineWidth, style.outlineColor),
        style.boxShadow === 'none' ? '' : style.boxShadow,
        line(style.borderBottomStyle, style.borderBottomWidth, style.borderBottomColor),
      ]
    })

    // 서서히 바뀌는 모양은 재는 동안만 바로 바뀌게 한다
    const still = document.createElement('style')
    still.textContent = '*, *::before, *::after { transition: none !important; }'
    document.head.append(still)
    const focused = look()
    element.blur()
    const plain = look()
    element.focus({ preventScroll: true })
    still.remove()
    return { lost: false, visible: focused.some((marks, i) => marks.some((mark, k) => mark !== '' && mark !== plain[i][k])), name }
  })
}

async function focusedName(page: Page) {
  return page.evaluate(() => (document.activeElement?.getAttribute('aria-label') || document.activeElement?.textContent || '').trim())
}
