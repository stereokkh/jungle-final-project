// 카드에 마우스를 올리면 썸네일의 색으로 바탕을 물들인다. 색은 처음 올렸을 때 한 번만 뽑는다.
// 다른 주소의 그림을 읽는 것이 막혀 있으면(CORS) CSS가 영상마다 정해 둔 색(--hue)을 쓴다.
const colors = new Map<string, Promise<string | null>>()
const SIZE = 16

async function colorOf(url: string): Promise<string | null> {
  const image = new Image()
  image.crossOrigin = 'anonymous'
  image.src = url
  try {
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = SIZE
    const context = canvas.getContext('2d')!
    context.drawImage(image, 0, 0, SIZE, SIZE)
    const { data } = context.getImageData(0, 0, SIZE, SIZE)
    // 회색보다 색이 뚜렷한 점을 더 많이 센다
    const sum = [0, 0, 0]
    let total = 0
    for (let at = 0; at < data.length; at += 4) {
      const dot = [data[at], data[at + 1], data[at + 2]]
      const weight = 1 + Math.max(...dot) - Math.min(...dot)
      dot.forEach((value, index) => { sum[index] += value * weight })
      total += weight
    }
    return `rgb(${sum.map((value) => Math.round(value / total)).join(' ')})`
  } catch {
    return null
  }
}

export async function glow(card: HTMLElement, url: string | null) {
  if (!url || card.style.getPropertyValue('--glow')) return
  if (!colors.has(url)) colors.set(url, colorOf(url))
  const color = await colors.get(url)
  if (color) card.style.setProperty('--glow', color)
}
