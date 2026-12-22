import { useAppState, type Mode, type Theme } from '../AppState';
import Dialog from './Dialog';

// 스위치 두 개는 같은 값(mode) 하나를 본다. 그래서 하나를 켜면 다른 하나는 꺼진다(상단 바 지원 버튼·라이브 버튼과 같은 규칙).
interface Row {
  key: Mode;
  title: string;
  desc: string;
}

const ROWS: Row[] = [
  {
    key: 'visual',
    title: '시각 지원',
    desc: '음성 해설 켜기, 화면 낭독기용 장면 설명',
  },
  {
    key: 'hearing',
    title: '청각 지원',
    desc: '자막 항상 켜기, 말하는 사람 표시, 소리 자막',
  },
];

const THEMES: { k: Theme; t: string }[] = [
  { k: 'light', t: '밝게' },
  { k: 'dark', t: '어둡게' },
];

/** 접근성 빠른 설정 패널(3쪽): 시각 지원·청각 지원 스위치 + 자막 설정 열기 */
export default function QuickSettings({ onClose, onOpenCaptionSettings }: { onClose: () => void; onOpenCaptionSettings: () => void }) {
  const { mode, setMode, theme, setTheme } = useAppState();

  const toggle = (row: Row) => {
    const on = mode === row.key;
    setMode(on ? 'basic' : row.key);
  };

  return (
    <Dialog
      title="접근성 빠른 설정"
      name="접근성"
      subtitle="바꾸면 바로 적용되고, 로그인 없이 이 기기에 저장됩니다."
      onClose={onClose}
      firstFocusSelector="[role=switch]"
    >
      {ROWS.map((row) => {
        const on = mode === row.key;
        return (
          <div className="switch-row" key={row.key}>
            <div>
              <strong>{row.title}</strong>
              <p className="muted small">{row.desc}</p>
            </div>
            <button
              role="switch"
              aria-checked={on}
              aria-label={row.title} // 켜짐·꺼짐은 스위치가 스스로 읽는다
              className={`switch ${on ? 'on' : ''}`}
              onClick={() => toggle(row)}
            >
              {on ? '켜짐 · 바로 적용' : '꺼짐'}
            </button>
          </div>
        );
      })}
      <div className="switch-row theme-row">
        <div>
          <strong>화면 테마</strong>
        </div>
        <div className="row" role="group" aria-label="테마">
          {THEMES.map((o) => (
            <button
              key={o.k}
              type="button"
              className={`pill ${theme === o.k ? 'on' : ''}`}
              aria-pressed={theme === o.k}
              onClick={() => setTheme(o.k)}
            >
              {theme === o.k && <span aria-hidden="true">✓ </span>}
              {o.t}
            </button>
          ))}
        </div>
      </div>
      <button className="btn outline wide" aria-label="자막 설정" onClick={onOpenCaptionSettings}>
        자막 설정 열기 (글자 크기·색·움직임)
      </button>
    </Dialog>
  );
}
