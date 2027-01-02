import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, type TestInfo } from '@playwright/test'

// docs/a11y-rules.md의 자동 검사: axe로 WCAG 2.2 AA 기준을 보고 오류 0개.
// axe DevTools(크롬 확장)와 같은 검사 엔진(axe-core)을 쓴다. "Needs review"(incomplete)는 사람이 직접 보므로 여기서 세지 않는다.
export const WCAG_22_AA = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa']

// 화면 하나를 검사하고, 오류가 있으면 규칙과 개수, 걸린 요소를 남긴다.
// 한 화면에서 오류가 나와도 다른 화면 검사는 이어서 하도록 expect.soft를 쓴다.
export async function expectNoViolations(page: Page, testInfo: TestInfo, where: string, include?: string) {
  let builder = new AxeBuilder({ page }).withTags(WCAG_22_AA)
  if (include) builder = builder.include(include)
  const { violations } = await builder.analyze()
  const lines = violations.map((item) => `${item.id} (${item.impact}) ${item.nodes.length}개: ${item.help} → ${item.nodes.slice(0, 3).map((node) => node.target.join(' ')).join(', ')}`)
  if (violations.length > 0) {
    await testInfo.attach(`axe-${where}.json`, { body: JSON.stringify(violations, null, 2), contentType: 'application/json' })
    console.log(`[a11y] ${where}\n  ${lines.join('\n  ')}`)
  }
  expect.soft(lines, `${where}: WCAG 2.2 AA 자동 검사 오류`).toEqual([])
}
