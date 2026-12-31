import type { CaptionColor, CaptionFont } from '../../a11y/support'

// 자막 글자 크기(px). 휴대폰에서는 player.css가 0.76배로 줄여서 가장 큰 것이 30.4px이다. 더 키우면 긴 대사가 휴대폰의 영상을 다 가린다
export const CAPTION_SIZE = { min: 18, max: 40, step: 2 }
export const captionSizeBy = (size: number, steps: number) => Math.max(CAPTION_SIZE.min, Math.min(CAPTION_SIZE.max, size + steps * CAPTION_SIZE.step))

// 자막 글자색. 모두 밝은 색이라 검은 자막 배경이나 글자의 검은 테두리(player.css)와 대비가 4.5:1을 넘는다
export const CAPTION_COLORS: Record<CaptionColor, string> = {
  white: '#ffffff', yellow: '#ffe14d', orange: '#ffb35c', pink: '#ffa3d1', violet: '#cdb4ff', blue: '#a8ccff', cyan: '#7fe3ff', green: '#9bf08a',
}

// 자막 글꼴. 아직 받지 못했거나 그 글꼴에 없는 글자는 화면의 글꼴로 나온다
const fallback = "'Pretendard Variable', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"
export const captionFontOf = (font: CaptionFont) => (font === 'pretendard' ? fallback : `'${font}', ${fallback}`)
