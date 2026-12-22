import { useEffect, useLayoutEffect, useState, type RefObject } from 'react';
import { useAppState, type CaptionSettings } from '../AppState';
import type { TimedCue } from '../types';
import CaptionLine from './CaptionLine';

/**
 * 지금 시각(nowMs)에 걸친 cue만 골라 2단으로 쌓는다.
 * 위: 소리 자막(sfx·bgm), 아래: 대사 자막 (74·75쪽 배치)
 */
export function activeCues(cues: TimedCue[], nowMs: number) {
  // I3: 시작 포함·끝 제외
  return cues.filter((c) => c.startMs <= nowMs && nowMs < c.endMs);
}

/**
 * 큰 자막이 영상 위로 잘려 나가면 true. 화면은 이때 자막을 영상 아래에 그린다.
 * 한 번 내려오면 자막 설정이나 영상 폭이 바뀔 때까지 그대로 둔다(줄마다 위아래로 오가면 읽기 어렵다).
 */
export function useCaptionBelow(playerRef: RefObject<HTMLDivElement | null>) {
  const { caption } = useAppState();
  // 어떤 설정·폭에서 넘쳤는지를 적어 둔다. 지금 설정·폭과 다르면 옛 값이라 무시하고 다시 잰다
  const [width, setWidth] = useState(0);
  const [overflowed, setOverflowed] = useState<{ caption: CaptionSettings; width: number } | null>(null);
  const below = overflowed?.caption === caption && overflowed.width === width;

  useEffect(() => {
    const player = playerRef.current;
    if (!player) return;
    const watcher = new ResizeObserver(() => {
      // 자막이 내려와 스크롤바가 생기면 폭이 조금 준다. 그 정도(20px)는 무시해야 위아래로 되풀이하지 않는다
      const next = player.offsetWidth;
      setWidth((now) => (Math.abs(next - now) <= 20 ? now : next));
    });
    watcher.observe(player);
    return () => watcher.disconnect();
  }, [playerRef]);
  // 줄이 바뀔 때마다 재야 해서 의존 목록을 두지 않는다
  useLayoutEffect(() => {
    const player = playerRef.current;
    const layer = player?.querySelector('.caption-layer');
    if (!below && player && layer && layer.getBoundingClientRect().top < player.getBoundingClientRect().top) setOverflowed({ caption, width });
  });
  return below;
}

/** 소리가 겹치면 한 줄만 보여 준다: 중요한 소리 → 효과음 → 음악. 순위가 같으면 나중에 시작한 것.
 *  음악은 길게 이어져서, 시작 순서만 보면 먼저 난 사이렌이 가려진다 */
const soundRank = (c: TimedCue) => (c.important || c.urgent ? 2 : c.cueType === 'sfx' ? 1 : 0);
const pickSound = (cues: TimedCue[]) =>
  cues.filter((c) => c.cueType !== 'dialogue').sort((a, b) => soundRank(a) - soundRank(b) || a.startMs - b.startMs).slice(-1);

interface Props {
  cues: TimedCue[];
  nowMs: number;
  showSpeaker: boolean;
  showSound: boolean;
}

export default function CaptionLayer({ cues, nowMs, showSpeaker, showSound }: Props) {
  const active = activeCues(cues, nowMs);
  const sound = showSound ? pickSound(active) : [];
  const dialogue = active.filter((c) => c.cueType === 'dialogue');

  return (
    <div className="caption-layer" aria-live="off">
      {sound.map((c) => (
        <CaptionLine key={c.id} cue={c} showSpeaker={showSpeaker} />
      ))}
      {dialogue.map((c) => (
        <CaptionLine key={c.id} cue={c} showSpeaker={showSpeaker} />
      ))}
    </div>
  );
}
