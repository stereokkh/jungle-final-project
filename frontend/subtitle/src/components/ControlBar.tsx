export const fmt = (ms: number) => {
  const s = Math.floor(ms / 1000);
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
};

// 낭독기용 시간 문장: 280000 → "4분 40초"
export const spoken = (ms: number) => {
  const s = Math.floor(ms / 1000);
  const m = Math.floor(s / 60);
  return m ? `${m}분 ${s % 60}초` : `${s}초`;
};

export interface Volume {
  level: number; // 0~100
  muted: boolean;
}

interface Props {
  playing: boolean;
  onTogglePlay: () => void;
  nowMs: number;
  lengthMs: number;
  onSeek: (ms: number) => void;
  ccOn: boolean;
  onToggleCC: () => void;
  transcriptOn: boolean;
  onToggleTranscript?: () => void;
  onOpenSettings: () => void;
  settingsOpen: boolean;
  adOn: boolean;
  onToggleAD: () => void;
  layoutOpen: boolean;
  onToggleLayout?: () => void;
  onPrev?: () => void; // 없으면 버튼을 막는다(앞서 본 영상이 없을 때)
  onNext?: () => void;
  volume: Volume;
  onVolume: (v: Volume) => void;
  full: boolean;
  onToggleFull: () => void;
}

/** 컨트롤 바 (121쪽). 켜짐은 아이콘 아래 밑줄로 표시. 낭독기는 aria-label로 이름을 읽는다. */
export default function ControlBar({
  playing, onTogglePlay, nowMs, lengthMs, onSeek,
  ccOn, onToggleCC, transcriptOn, onToggleTranscript, onOpenSettings, settingsOpen, adOn, onToggleAD,
  layoutOpen, onToggleLayout, onPrev, onNext, volume, onVolume, full, onToggleFull,
}: Props) {
  const silent = volume.muted || volume.level === 0;
  return (
    <div className="control-bar">
      <input
        className="progress"
        type="range"
        min={0}
        max={lengthMs}
        step={1000}
        value={nowMs}
        aria-label="재생 위치"
        // 값이 밀리초라 낭독기가 "28만"처럼 읽던 것을 시간 문장으로 읽게 한다
        aria-valuetext={spoken(nowMs)}
        onChange={(e) => onSeek(Number(e.target.value))}
      />
      <div className="row between">
        <div className="row">
          <button className="icon" aria-label={playing ? '일시정지' : '재생'} onClick={onTogglePlay}>
            {playing ? '❚❚' : '▶'}
          </button>
          <button className="icon" aria-label="이전 영상" data-tip="이전 영상" disabled={!onPrev} onClick={onPrev}>⏮</button>
          <button className="icon" aria-label="다음 영상" data-tip="다음 영상" disabled={!onNext} onClick={onNext}>⏭</button>
          <span className="volume">
            {/* 0까지 내린 뒤 누르면 소리가 안 나오므로 50으로 올린다 */}
            <button
              className="icon"
              aria-label="음소거"
              data-tip="음소거"
              aria-pressed={silent}
              onClick={() => onVolume(silent ? { level: volume.level || 50, muted: false } : { ...volume, muted: true })}
            >
              {silent ? '🔇' : '🔊'}
            </button>
            <input
              type="range"
              min={0}
              max={100}
              step={5}
              value={silent ? 0 : volume.level}
              aria-label="음량"
              onChange={(e) => onVolume({ level: Number(e.target.value), muted: false })}
            />
          </span>
          <span className="time">
            {fmt(nowMs)} / {fmt(lengthMs)}
          </span>
        </div>
        {/* data-tip: 마우스를 올리면 뜨는 말풍선(platform.css). title을 쓰면 낭독기가 한 번 더 읽어서 쓰지 않는다 */}
        <div className="row">
          {onToggleTranscript && (
            <button className={`icon ${transcriptOn ? 'on' : ''}`} aria-label="대본" data-tip="대본" aria-pressed={transcriptOn} onClick={onToggleTranscript}>
              ☰
            </button>
          )}
          {/* 대본 바로 옆에 둔다: 떨어져 있으면 ▭가 영화관 모드 버튼처럼 보인다 */}
          {onToggleLayout && (
            <button
              className={`icon layout-toggle ${layoutOpen ? 'on' : ''}`}
              aria-label="대본 위치 조정" // 낭독기는 이 이름만 읽는다. 말이 더 붙는 aria-haspopup·title은 쓰지 않는다
              data-tip="대본 위치"
              disabled={!transcriptOn}
              onClick={onToggleLayout}
            >
              ▭
            </button>
          )}
          <button className={`icon cc ${ccOn ? 'on' : ''}`} aria-label="자막" data-tip="자막" aria-keyshortcuts="C" aria-pressed={ccOn} onClick={onToggleCC}>
            CC
          </button>
          <button className={`icon cc ${adOn ? 'on' : ''}`} aria-label="음성 해설" data-tip="음성 해설" aria-keyshortcuts="D" aria-pressed={adOn} onClick={onToggleAD}>
            AD
          </button>
          {/* 오른쪽 자막 설정 칸을 여닫는 버튼이라 Tab에서 뺐다(마우스로만). 키보드는 상단 바 접근성 → 자막 설정 열기 */}
          <button
            className={`icon ${settingsOpen ? 'on' : ''}`}
            aria-label="자막 설정"
            data-tip="자막 설정"
            tabIndex={-1}
            onClick={onOpenSettings}
          >
            ⚙
          </button>
          <button className={`icon ${full ? 'on' : ''}`} aria-label="전체 화면" data-tip="전체 화면" aria-pressed={full} onClick={onToggleFull}>⛶</button>
        </div>
      </div>
    </div>
  );
}
