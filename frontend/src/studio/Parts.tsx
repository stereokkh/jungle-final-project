import { announce } from '../a11y/announce'

// 화면 글자에서 「해설·자막」처럼 가운뎃점으로 이은 낱말은 가운뎃점 양옆에 보이지 않는 글자(U+2060, 줄바꿈 막기)를 넣어
// 「해설·」에서 줄이 끊기지 않게 했다. 화면 낭독기는 이 글자를 읽지 않는다.

// 클립보드에 복사하고 결과를 알린다
export async function copyText(value: string, name: string) {
  try {
    await navigator.clipboard.writeText(value)
    announce(`${name}를 복사했습니다.`)
  } catch {
    announce(`${name}를 복사하지 못했습니다. 글자를 길게 눌러 직접 골라서 복사해 주세요.`)
  }
}
