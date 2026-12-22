import CaptionLine from './CaptionLine';

/**
 * 지금 시각(nowMs)에 걸친 cue만 골라 2단으로 쌓는다.
 * 위: 소리 자막(sfx·bgm), 아래: 대사 자막 (74·75쪽 배치)
 */
export function activeCues(cues, nowMs) {
  // I3: 시작 포함·끝 제외
  return cues.filter((c) => c.startMs <= nowMs && nowMs < c.endMs);
}

export default function CaptionLayer({ cues, nowMs, showSpeaker, showSound }) {
  const active = activeCues(cues, nowMs);
  const sound = showSound ? active.filter((c) => c.cueType !== 'dialogue').slice(-1) : [];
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
