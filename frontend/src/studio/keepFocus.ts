import type { MouseEvent } from 'react'

const FOCUSABLE = 'a[href], button, input, select, textarea, summary, [tabindex="0"]'

// 버튼을 누른 결과로 그 버튼이 사라지면(지운 줄, 「보냄」으로 바뀐 칸 등) 초점이 <body>로 떨어져, 키보드와 화면 낭독기를
// 쓰는 사람은 화면 맨 위부터 다시 찾아가야 한다. 누르기 전의 차례를 기억해 두었다가 바로 다음 것으로, 없으면 바로 앞의 것으로,
// 그것도 없으면 화면 제목으로 초점을 옮긴다. 초점을 스스로 옮기는 화면(검수의 [승인] 등)은 그대로 둔다.
// 스튜디오 본문(<main>)의 onClickCapture에 붙인다. Enter와 스페이스로 눌러도 click이 온다.
export function keepFocus(event: MouseEvent<HTMLElement>) {
  const main = event.currentTarget
  const pressed = (event.target as HTMLElement).closest<HTMLElement>(FOCUSABLE)
  if (!pressed) return
  const order = [...main.querySelectorAll<HTMLElement>(FOCUSABLE)]
  const at = order.indexOf(pressed)
  setTimeout(() => {
    if (document.activeElement !== document.body) return
    const usable = (item: HTMLElement) => item.isConnected && item.checkVisibility() && !item.matches(':disabled')
    const next = order.slice(at + 1).find(usable) ?? order.slice(0, at).reverse().find(usable) ?? main.querySelector('h1')
    next?.focus()
  }, 50) // 화면을 다시 그리고, 스스로 초점을 옮기는 화면이 먼저 옮긴 뒤에 본다
}
