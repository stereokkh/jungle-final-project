import { SEEK_STEPS, useAppState, type Theme } from '../AppState';

const THEMES: { k: Theme; t: string }[] = [
  { k: 'light', t: '밝게' },
  { k: 'dark', t: '어둡게' },
];
const KEYS = [
  ['Space 또는 K', '재생, 일시정지'],
  ['← →', '뒤로, 앞으로 이동'],
  ['→ (라이브)', '늦어진 방송을 실시간으로'],
  ['C', '자막 켜기, 끄기'],
  ['D', '음성 해설 켜기, 끄기'],
];

interface PickProps<T> {
  title: string;
  desc?: string;
  options: { k: T; t: string }[];
  value: unknown;
  onPick: (value: T) => void;
}

/** 여러 개 중 하나를 고르는 설정 한 줄 */
function PickRow<T extends string | number>({ title, desc, options, value, onPick }: PickProps<T>) {
  return (
    <div className="switch-row">
      <div>
        <strong>{title}</strong>
        {desc && <p className="muted small">{desc}</p>}
      </div>
      <div className="row" role="group" aria-label={title}>
        {options.map((o) => (
          <button key={o.k} type="button" className={`pill ${value === o.k ? 'on' : ''}`} aria-pressed={value === o.k} onClick={() => onPick(o.k)}>
            {value === o.k && <span aria-hidden="true">✓ </span>}
            {o.t}
          </button>
        ))}
      </div>
    </div>
  );
}

/** 설정: 접근성이 아닌 것(테마, 이동 간격, 기록)을 바꾸고, 접근성·자막 설정 창으로 이어 준다. 바꾸면 바로 저장된다. */
export default function SettingsPage({ onOpenAccess, onOpenCaption }: { onOpenAccess: () => void; onOpenCaption: () => void }) {
  const { theme, setTheme, library, updateLibrary } = useAppState();
  return (
    <section className="home settings-page" aria-labelledby="settings-title">
      <h1 id="settings-title" className="list-title">
        설정
      </h1>
      <p className="muted">바꾸면 바로 적용되고, 이 기기에 저장됩니다.</p>

      <h2>화면과 재생</h2>
      <PickRow title="화면 테마" options={THEMES} value={theme} onPick={setTheme} />
      <PickRow
        title="이동 간격"
        desc="영상에서 ← → 키를 한 번 누를 때 움직이는 시간"
        options={SEEK_STEPS.map((s) => ({ k: s, t: `${s}초` }))}
        value={library.seekSec}
        onPick={(seekSec) => updateLibrary({ seekSec })}
      />

      <h2>기록</h2>
      <div className="switch-row">
        <div>
          <strong>시청 기록 저장</strong>
          <p className="muted small">끄면 새로 보는 영상을 기록하지 않습니다. 이미 있는 기록은 남습니다.</p>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={library.keepHistory}
          aria-label="시청 기록 저장"
          className={`switch ${library.keepHistory ? 'on' : ''}`}
          onClick={() => updateLibrary({ keepHistory: !library.keepHistory })}
        >
          {library.keepHistory ? '켜짐' : '꺼짐'}
        </button>
      </div>

      <h2>자막과 접근성</h2>
      <div className="row">
        <button type="button" className="btn outline" aria-haspopup="dialog" onClick={onOpenAccess}>
          접근성 설정
        </button>
        <button type="button" className="btn outline" aria-haspopup="dialog" onClick={onOpenCaption}>
          자막 설정
        </button>
      </div>

      <h2>영상 단축키</h2>
      <dl className="key-list">
        {KEYS.map(([key, what]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{what}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
