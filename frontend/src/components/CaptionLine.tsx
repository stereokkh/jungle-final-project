import type { CSSProperties } from 'react';
import { COLORS, EDGE_COLORS, useAppState, type CaptionSettings, type EdgeKind, type FontKind } from '../AppState';
import type { LineCue } from '../types';

// 글꼴 4개는 자막웹_할일정리.html 기준: 고딕·명조·둥근 글꼴·카툰·예능.
// 고정폭은 사용자가 고르는 글꼴이 아니라 전화 목소리에 자동 적용하는 값이라 여기서 뺐다.
// 괄호 안은 I3 fontKey: pretendard, maruburi, nanum-square-round, hakgyo-dunggeunmiso
const FONT: Record<FontKind, string> = {
  gothic: 'Pretendard, "Malgun Gothic", sans-serif',
  serif: 'MaruB, Batang, "AppleMyungjo", serif',
  round: 'RoundB, Gulim, "Arial Rounded MT Bold", sans-serif',
  cartoon: 'CartoonB, RoundB, "Malgun Gothic", sans-serif',
};

// I3 규칙: 대사는 [화자] 문구, 효과음은 [문구], 음악은 [♪ 문구]. 이미 대괄호면 다시 붙이지 않는다.
export function formatCue(cue: LineCue) {
  if (cue.cueType === 'dialogue') return { tag: cue.speaker ? `[${cue.speaker}]` : null, body: cue.text };
  const inner = cue.cueType === 'bgm' ? `♪ ${cue.text}` : cue.text;
  return { tag: null, body: inner.startsWith('[') ? inner : `[${inner}]` };
}

// 글자 테두리 모양. 크기는 em(글자 크기 기준)이라 글자를 키우거나 줄이면 테두리도 같이 변한다.
const ring = (r: number, color: string) =>
  Array.from({ length: 16 }, (_, i) => {
    const a = (i * Math.PI) / 8;
    return `${(Math.cos(a) * r).toFixed(3)}em ${(Math.sin(a) * r).toFixed(3)}em 0 ${color}`;
  });
const steps = (color: string, sizes: number[]) => sizes.map((d) => `${d}em ${d}em 0 ${color}`);
// tint = 파스텔 테두리, rim = 그 바깥의 검은 선
const EDGE: Record<Exclude<EdgeKind, 'none'>, { tint: (color: string) => string[]; rim: (color: string) => string[] }> = {
  shade: { tint: (c) => steps(c, [0.03, 0.06]), rim: (k) => [...ring(0.045, k), ...steps(k, [0.05, 0.08, 0.11])] },
  outline: { tint: (c) => ring(0.06, c), rim: (k) => ring(0.1, k) },
  soft: { tint: (c) => [`0.06em 0.06em 0.15em ${c}`, `0.06em 0.06em 0.26em ${c}`], rim: (k) => ring(0.045, k) },
};

/** 자막 한 줄. 자막 설정이 여기서 한 번에 적용된다. */
export default function CaptionLine({ cue, showSpeaker = true, settings }: { cue: LineCue; showSpeaker?: boolean; settings?: CaptionSettings }) {
  const { caption } = useAppState();
  const s = settings || caption;
  const picked = COLORS.find((c) => c.key === s.color);
  const color = picked?.css ?? '#fff';
  const { tag, body } = formatCue(cue);
  const isSound = cue.cueType !== 'dialogue';
  const lightBox = !isSound && !!picked?.lightBox; // 소리 자막은 늘 하늘색이라 검은 바탕 그대로 둔다
  const edge = s.edge === 'none' ? undefined : EDGE[s.edge];
  const edgeColor = (EDGE_COLORS.find((c) => c.key === s.edgeColor) ?? EDGE_COLORS[0]).css;

  // [AI 연결] AI 연출 매퍼가 보낸 cue.styleOverride(fontKey)·cue.motion(키프레임)은 아직 안 쓴다.
  //   지금은 사용자 자막 설정만 적용. 둘이 부딪치면 사용자 설정이 이긴다(I3 규칙 1).
  const style = {
    // 소리 자막은 대사보다 조금 작게(0.85). 가장 작게 줄여도 12px 아래로는 내려가지 않는다
    fontSize: `max(12px, calc(var(--caption-base) * ${(s.fontScale / 100) * (isSound ? 0.85 : 1)}))`,
    fontFamily: FONT[s.font] ?? FONT.gothic, // 예전에 저장된 'mono' 같은 값은 고딕으로
    color: isSound ? '#8fd3ff' : color, // 소리 자막은 하늘색으로 구분(74·75쪽)
    background: `rgba(${lightBox ? '255,255,255' : '0,0,0'},${s.boxOpacity / 100})`,
    '--speaker': lightBox ? '#0b4f9e' : '#8fd3ff',
    boxShadow: s.boxOpacity === 0 ? 'none' : undefined, // 바탕을 없애면 상자 그림자도 없앤다
  } as CSSProperties; // '--speaker' 같은 CSS 변수는 React 타입에 없다
  // React는 문자열을 textContent처럼 넣으므로 꺾쇠·따옴표가 깨지지 않는다
  const words = (
    <>
      {tag && showSpeaker && <span className="speaker">{tag} </span>}
      <span>{body}</span>
    </>
  );

  const motionClass = s.motion === 'off' ? '' : `motion-${s.motion}${cue.urgent ? ' urgent' : ''}`;

  return (
    <div className={`caption-line ${isSound ? 'sound' : 'dialogue'} ${motionClass}`} style={style}>
      {/* 같은 글을 세 층으로 겹친다: 검은 선 → 파스텔 테두리 → 글자.
          테두리만 옅게 하려고 층을 나눴다(그림자 색마다 투명하게 하면 겹친 곳이 진해진다). 낭독기는 글자 층만 읽는다 */}
      <div className="caption-stack" style={{ opacity: s.textOpacity / 100 }}>
        {/* 자막 바탕이 옅으면 밝은 장면에서 파스텔만으로는 글자가 안 읽혀서 바탕과 같은 색(검정 또는 흰색) 선을 두른다 */}
        {edge && s.boxOpacity < 100 && (
          <span className="caption-edge" aria-hidden="true" style={{ textShadow: edge.rim(lightBox ? '#fff' : '#111').join(',') }}>
            {words}
          </span>
        )}
        {edge && (
          <span className="caption-edge" aria-hidden="true" style={{ textShadow: edge.tint(edgeColor).join(','), opacity: s.edgeOpacity / 100 }}>
            {words}
          </span>
        )}
        <span className="caption-words">{words}</span>
      </div>
    </div>
  );
}
