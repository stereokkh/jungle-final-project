import type { Page } from '@playwright/test'
import { expect, expectAnnounced, test, useServer } from './fixtures'

// #100 공통 예외 처리. 문구는 docs/ux-messages.md를 따른다.

// 파일 하나의 함수가 화면을 그릴 때 오류를 내게 한다. window.fixed를 켜면 고쳐진다.
async function breakScreen(page: Page, file: string, start: string) {
  await page.route(`**/src/${file}*`, async (route) => {
    const response = await route.fetch()
    const code = await response.text()
    expect(code).toContain(start)
    await route.fulfill({ response, body: code.replace(start, `${start} if (!window.fixed) throw new Error('시험으로 낸 오류');`) })
  })
}
const fix = (page: Page) => page.evaluate(() => { Object.assign(window, { fixed: true }) })
const STOPPED = '화면을 보여 주지 못했습니다'

test('화면 하나가 멈춰도 메뉴는 그대로이고, 다시 시도하거나 다른 화면으로 갈 수 있다', async ({ signedIn: page }) => {
  await breakScreen(page, 'pages/LivesPage.tsx', 'export default function LivesPage() {')
  await page.goto('/#/live')
  const title = page.getByRole('heading', { level: 1, name: STOPPED })
  await expect(title).toBeFocused()
  await expect(page).toHaveTitle(`${STOPPED} - Audivia`)
  await expect(page.getByRole('searchbox').or(page.getByRole('combobox')).first()).toBeVisible()

  // 고쳐지지 않았으면 다시 눌러도 같은 안내를 읽는다
  await page.getByRole('button', { name: '다시 시도' }).click()
  await expect(title).toBeFocused()

  // 다른 화면으로 가면 안내가 사라진다
  await page.getByRole('link', { name: '홈으로 이동' }).click()
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
  await expect(title).toHaveCount(0)

  await page.goBack()
  await expect(title).toBeFocused()
  await fix(page)
  await page.getByRole('button', { name: '다시 시도' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '라이브' })).toBeFocused()
})

test('스튜디오 화면 하나가 멈춰도 스튜디오 메뉴로 다른 화면에 갈 수 있다', async ({ page }) => {
  await breakScreen(page, 'studio/RevenuePage.tsx', 'export default function RevenuePage() {')
  await page.goto('/#/studio/revenue')
  await expect(page.getByRole('heading', { level: 1, name: STOPPED })).toBeFocused()
  await page.getByRole('navigation', { name: '스튜디오 메뉴' }).getByRole('link', { name: '대시보드' }).click()
  await expect(page.getByRole('heading', { level: 1, name: '대시보드' })).toBeVisible()
})

test('위쪽 줄까지 멈춰도 하얀 화면 대신 안내가 나오고 다시 시도할 수 있다', async ({ signedIn: page }) => {
  await breakScreen(page, 'app/TopBar.tsx', await topBarStart(page))
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: STOPPED })).toBeFocused()
  await fix(page)
  await page.getByRole('button', { name: '다시 시도' }).click()
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
})
async function topBarStart(page: Page) {
  const code = await (await page.request.get('/src/app/TopBar.tsx')).text()
  return code.match(/export default function TopBar\([^)]*\) \{/)![0]
}

test('인터넷이 끊기면 이어질 때까지 알리고, 이어지면 알려 준다', async ({ signedIn: page, context }) => {
  await page.goto('/')
  await expect(page.locator('main a[href*="/watch/"]').first()).toBeVisible()
  const bar = page.locator('.offline')
  await expect(bar).toHaveCount(0)

  await context.setOffline(true)
  await expect(bar).toHaveText('인터넷 연결이 끊겼습니다. 연결을 확인해 주세요.')
  await expectAnnounced(page, '인터넷 연결이 끊겼습니다.')

  await context.setOffline(false)
  await expect(bar).toHaveCount(0)
  await expect(page.locator('.toast')).toHaveText('인터넷에 다시 연결됐습니다.')
})

const SERVER = '잠시 문제가 생겼습니다. 잠시 뒤에 다시 시도해 주세요.'
const NETWORK = '인터넷 연결을 확인하고 다시 시도해 주세요.'

// [다시 시도]를 눌러도 보던 자리를 잃지 않는다. 기다리는 동안과 또 실패했을 때는 초점이 버튼에 남고, 받으면 바로 앞의 제목으로 간다
const retry = (page: Page) => page.getByRole('button', { name: '다시 시도' })
const EMPTY = { items: [], next_page: null }
const AT = '2026-12-01T00:00:00Z'
const VIDEO = {
  video_id: 'v1', title: '다시 받은 영상', description: '', channel: { name: '채널' }, category: '요리', duration_ms: 200_000,
  view_count: 0, published_at: AT, tracks: { description: null, captions: null },
  thumbnail_url: null, playback_url: null as string | null, license_url: null, credit: null,
}

test('목록을 받지 못하면 서버 오류와 연결 끊김을 나눠 알리고, 다시 시도하면 받는다', async ({ page }) => {
  let answer: 'error' | 'cut' | 'ok' = 'error'
  await useServer(page, async (route) => {
    if (answer === 'ok') await new Promise((done) => setTimeout(done, 300))
    return answer === 'cut' ? route.abort() : route.fulfill(answer === 'ok' ? { json: EMPTY } : { status: 500, json: {} })
  })
  await page.goto('/#/live')
  const alert = page.getByRole('alert').filter({ hasText: '라이브' })
  await expect(alert).toHaveText(`라이브 목록을 불러오지 못했습니다. ${SERVER}`)
  answer = 'cut'
  await retry(page).focus()
  await page.keyboard.press('Enter')
  // 바로 또 실패해도 다시 받고 있다는 글이 잠깐 보인다
  await expect(alert).toHaveText('라이브를 불러오고 있습니다.')
  await expect(retry(page)).toHaveAttribute('aria-disabled', 'true')
  await expect(retry(page)).toBeFocused()
  await expect(alert).toHaveText(`라이브 목록을 불러오지 못했습니다. ${NETWORK}`)
  await expect(retry(page)).toBeFocused()
  answer = 'ok'
  await page.keyboard.press('Enter')
  await expect(page.getByText('지금 방송 중인 라이브가 없습니다.')).toBeVisible()
  await expect(page.getByRole('heading', { name: '지금 방송 중' })).toBeFocused()
  await expectAnnounced(page, '라이브 목록을 불러왔습니다.')
  await expect(retry(page)).toHaveCount(0)
})

for (const visual of [false, true]) {
  test(`${visual ? '시각 지원' : '기본'} 화면의 검색을 다시 시도하면 결과 제목으로 초점이 가고 개수를 알린다`, async ({ page }) => {
    if (visual) await page.addInitScript(() => localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home' })))
    let broken = true
    await useServer(page, (route) => {
      if (!new URL(route.request().url()).pathname.endsWith('/search')) return route.fulfill({ json: EMPTY })
      return broken ? route.abort() : route.fulfill({ json: { items: [VIDEO], next_page: null } })
    })
    await page.goto('/#/search?q=여행')
    await expect(page.getByRole('alert')).toHaveText(NETWORK)
    await retry(page).focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('alert')).toHaveText('찾고 있습니다.')
    await expect(page.getByRole('alert')).toHaveText(NETWORK)
    await expect(retry(page)).toBeFocused()
    broken = false
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', { level: 1, name: /여행.*1개/ })).toBeFocused()
    await expectAnnounced(page, '영상 1개를 찾았습니다.')
  })

  test(`${visual ? '시각 지원' : '기본'} 화면의 댓글을 다시 받거나 더 받아도 자리를 잃지 않는다`, async ({ page }) => {
    if (visual) await page.addInitScript(() => localStorage.setItem('audivia.support', JSON.stringify({ visual: true, start: 'home' })))
    let broken = true
    const comment = (id: number) => ({ id, name: `시청자${id}`, text: `댓글 ${id}`, like_count: 0, my_vote: null, mine: false, created_at: AT, edited_at: null, replies: [] })
    await useServer(page, (route) => {
      const { pathname, searchParams } = new URL(route.request().url())
      if (pathname.endsWith('/videos/v1')) return route.fulfill({ json: VIDEO })
      if (!pathname.endsWith('/comments')) return route.fulfill({ json: EMPTY })
      if (broken) return route.fulfill({ status: 500, json: {} })
      const first = searchParams.get('page') === '1'
      return route.fulfill({ json: { items: first ? [comment(1), comment(2)] : [comment(3)], total: 3, next_page: first ? 2 : null } })
    })
    await page.goto('/#/watch/v1')
    await expect(page.getByRole('alert')).toHaveText('댓글을 불러오지 못했습니다.')
    await retry(page).focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('alert')).toHaveText('댓글을 불러오고 있습니다.')
    await expect(page.getByRole('alert')).toHaveText('댓글을 불러오지 못했습니다.')
    await expect(retry(page)).toBeFocused()
    broken = false
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', { name: '댓글 3개' })).toBeFocused()
    await expectAnnounced(page, '댓글을 불러왔습니다.')

    // 더 받다가 실패해도 그대로이고, 받으면 새로 나온 첫 댓글로 간다
    broken = true
    await page.getByRole('button', { name: '댓글 더 보기' }).focus()
    await page.keyboard.press('Enter')
    await expect(retry(page)).toBeFocused()
    broken = false
    await page.keyboard.press('Enter')
    await expect(page.locator('li', { hasText: '댓글 3' }).locator(':focus')).toHaveCount(1)
  })
}

test('재생하지 못한 영상을 다시 시도하면 버튼에 머물다가, 재생되면 플레이어로 초점이 간다', async ({ page }) => {
  // 영상 주소를 붙이는 일만 시험용으로 바꾼다. window.fixed를 켜면 소리 없는 30초짜리 소리 파일을 붙인다
  await page.route('**/src/features/player/attachHls.ts*', (route) => route.fulfill({ contentType: 'text/javascript', body: `
    const silence = () => {
      const size = 8000 * 30, view = new DataView(new ArrayBuffer(44 + size))
      const put = (at, text) => [...text].forEach((letter, index) => view.setUint8(at + index, letter.charCodeAt(0)))
      put(0, 'RIFF'); view.setUint32(4, 36 + size, true); put(8, 'WAVEfmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
      view.setUint32(24, 8000, true); view.setUint32(28, 8000, true); view.setUint16(32, 1, true); view.setUint16(34, 8, true); put(36, 'data'); view.setUint32(40, size, true)
      new Uint8Array(view.buffer, 44).fill(128)
      return URL.createObjectURL(new Blob([view.buffer], { type: 'audio/wav' }))
    }
    export const attachHls = (video) => async () => {
      if (!window.fixed) throw new Error('시험으로 낸 오류')
      video.src = silence()
    }` }))
  await useServer(page, (route) => route.fulfill({ json: new URL(route.request().url()).pathname.endsWith('/videos/v1') ? { ...VIDEO, playback_url: '/없는-영상.m3u8' } : EMPTY }))
  await page.goto('/#/watch/v1')
  const player = page.getByRole('region', { name: /^영상 플레이어, / })
  await player.getByRole('button', { name: '재생', exact: true }).first().click()
  const alert = player.getByRole('alert')
  await expect(alert).toHaveText('영상을 재생할 수 없습니다.')
  await retry(page).focus()
  await page.keyboard.press('Enter')
  await expect(alert).toHaveText('영상을 불러오고 있습니다.')
  await expect(alert).toHaveText('영상을 재생할 수 없습니다.')
  await expect(retry(page)).toBeFocused()
  await fix(page)
  await page.keyboard.press('Enter')
  await expect(player).toBeFocused()
  await expect(player.getByRole('button', { name: '일시정지' }).first()).toBeAttached()
  await expect(alert).toHaveCount(0)
})

test('영상을 받지 못하면 까닭을 알리고, 다시 시도한 뒤 플레이어로 초점이 간다', async ({ page }) => {
  let broken = true
  await useServer(page, (route) => {
    if (!new URL(route.request().url()).pathname.endsWith('/videos/v1')) return route.fulfill({ json: { items: [], next_page: null } })
    return broken ? route.fulfill({ status: 503, json: {} }) : route.fulfill({ json: VIDEO })
  })
  await page.goto('/#/watch/v1')
  await expect(page.getByRole('heading', { level: 1, name: '영상을 불러오지 못했습니다' })).toBeVisible()
  await expect(page.locator('main')).toContainText(SERVER)
  broken = false
  await page.getByRole('button', { name: '다시 시도' }).click()
  // 기본 화면은 영상을 열면 플레이어로 초점이 간다(#280). 플레이어 이름에 영상 제목이 들어 있어 화면 낭독기가 제목을 읽는다
  await expect(page.getByRole('heading', { level: 1, name: '다시 받은 영상' })).toBeVisible()
  await expect(page.getByRole('region', { name: /다시 받은 영상/ })).toBeFocused()
})
