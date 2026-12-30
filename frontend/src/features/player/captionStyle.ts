import type { CaptionColor } from '../../a11y/support'

// 자막 글자색. 모두 밝은 색이라 검은 자막 배경 위에서 대비가 4.5:1을 넘는다(배경 없음을 고르면 영상에 따라 달라진다)
export const CAPTION_COLORS: Record<CaptionColor, string> = {
  white: '#ffffff', yellow: '#ffe14d', orange: '#ffb35c', pink: '#ffa3d1', violet: '#cdb4ff', blue: '#a8ccff', cyan: '#7fe3ff', green: '#9bf08a',
}
