// 화면이 바뀐 사실을 스크린 리더에게 글로 알린다. 예) announce('구독했습니다.')
// 대화 상자가 열려 있으면 스크린 리더가 그 바깥을 읽지 않으므로 대화 상자 안의 알림 영역에 쓴다.
// 전체 화면일 때도 그 바깥은 읽지 않을 수 있어서, 전체 화면이 된 플레이어 안의 알림 영역에 쓴다.
// 그 밖에는 화면 전체의 알림 영역(AppLayout)에 쓴다. 플레이어 안의 영역은 전체 화면에서만 쓴다.
export function announce(text: string) {
  const scope = document.querySelector('dialog[open]') ?? document.fullscreenElement
  const region = scope?.querySelector('[data-announce]') ?? document.querySelector('[data-announce="page"]') ?? document.querySelector('[data-announce]')
  if (!region) return
  const line = document.createElement('p')
  line.textContent = text
  region.append(line)
  setTimeout(() => line.remove(), 5000)
}

// 알림 영역은 글이 들어오기 전부터 화면에 있어야 읽힌다. 그래서 빈 채로 미리 그려 둔다.
// page는 화면 전체의 영역이다. 대화 상자와 플레이어 안의 영역은 그 안에서만 쓴다.
export function AnnounceRegion({ page = false }: { page?: boolean }) {
  return <div className="sr-only" role="status" data-announce={page ? 'page' : ''} />
}
