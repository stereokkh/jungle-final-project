import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';

export type Mode = 'basic' | 'visual' | 'hearing';
export type Theme = 'light' | 'dark';
export type ColorKey = 'black' | 'yellow' | 'green' | 'cyan' | 'blue' | 'magenta' | 'red' | 'white';
export type EdgeColorKey = 'yellow' | 'pink' | 'sky' | 'mint' | 'lilac' | 'peach';
export type MotionLevel = 'much' | 'little' | 'off';
export type FontKind = 'gothic' | 'serif' | 'round' | 'cartoon';
export type EdgeKind = 'none' | 'shade' | 'outline' | 'soft';

export interface CaptionSettings {
  fontScale: number;
  color: ColorKey;
  boxOpacity: number;
  motion: MotionLevel;
  textOpacity: number;
  font: FontKind;
  edge: EdgeKind;
  edgeColor: EdgeColorKey;
  edgeOpacity: number;
}

export interface ColorOption<K extends string> {
  key: K;
  name: string;
  css: string;
}

// 자막 설정 패널(와이어프레임 117~120쪽)의 값. "이 기기에만 저장"이라 localStorage에 둔다.
const reduceMotion =
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export const DEFAULT_CAPTION: CaptionSettings = {
  fontScale: 100, // 50~160 (%). 100보다 작게 줄일 수도 있다
  color: 'white',
  boxOpacity: 100, // 자막 창 투명도 0~100 (100 = 꽉 찬 검정)
  motion: reduceMotion ? 'off' : 'much', // much | little | off — 기기 "동작 줄이기"면 처음부터 끔(115쪽)
  textOpacity: 100, // 25~100 (글자가 사라지지 않게 25까지만)
  font: 'gothic', // gothic | serif | round | cartoon
  edge: 'shade', // none | shade(명암) | outline(외곽선) | soft(번지는 그림자)
  edgeColor: 'pink', // EDGE_COLORS의 key
  edgeOpacity: 50, // 테두리 투명도 10~100
};

export const COLORS: ColorOption<ColorKey>[] = [
  { key: 'black', name: '검정', css: '#000000' },
  { key: 'yellow', name: '노랑', css: '#ffeb3b' },
  { key: 'green', name: '초록', css: '#00e676' },
  { key: 'cyan', name: '하늘', css: '#00e5ff' },
  { key: 'blue', name: '파랑', css: '#2962ff' },
  { key: 'magenta', name: '자홍', css: '#ff00aa' },
  { key: 'red', name: '빨강', css: '#ff1744' },
  { key: 'white', name: '흰색', css: '#ffffff' },
];

// 글자 테두리 색(파스텔). 검은 자막 바탕에서도 보인다
export const EDGE_COLORS: ColorOption<EdgeColorKey>[] = [
  { key: 'yellow', name: '노랑', css: '#ffe08a' },
  { key: 'pink', name: '분홍', css: '#ffb3c7' },
  { key: 'sky', name: '하늘', css: '#a9d8ff' },
  { key: 'mint', name: '민트', css: '#a8ebcf' },
  { key: 'lilac', name: '연보라', css: '#cdbcff' },
  { key: 'peach', name: '복숭아', css: '#ffc6a3' },
];

const STORAGE_KEY = 'audivia.captionSettings';
const MODES: Mode[] = ['basic', 'visual', 'hearing'];

interface AppStateValue {
  mode: Mode;
  setMode: (mode: Mode) => void;
  hearing: boolean;
  theme: string; // 저장된 값을 거르지 않고 그대로 쓰므로 Theme이 아니라 글자다
  setTheme: (theme: Theme) => void;
  caption: CaptionSettings;
  updateCaption: (patch: Partial<CaptionSettings>) => void;
  resetCaption: () => void;
  announce: (text: string) => void;
}

const AppContext = createContext<AppStateValue | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  // 지원 상태 세 가지: basic | visual | hearing (상단 바 접근성 옆 버튼 3개로 바꾼다)
  // 고른 값은 이 기기에 저장한다. 저장된 값이 없거나 모르는 값이면 청각 지원으로 시작한다.
  const [mode, setMode] = useState<Mode>(() => {
    const saved = localStorage.getItem('audivia.mode');
    return MODES.find((m) => m === saved) ?? 'hearing';
  });
  useEffect(() => {
    localStorage.setItem('audivia.mode', mode);
  }, [mode]);
  const [caption, setCaption] = useState<CaptionSettings>(() => {
    try {
      const stored: Partial<Omit<CaptionSettings, 'edge'>> & { edge?: EdgeKind | 'shadow' } = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
      const saved = { ...DEFAULT_CAPTION, ...stored };
      return { ...saved, edge: saved.edge === 'shadow' ? 'soft' : saved.edge }; // 'shadow'는 예전 이름 "그림자"
    } catch {
      return DEFAULT_CAPTION;
    }
  });
  // 화면 테마: light | dark. 빠른 설정 패널(1-2) "화면 테마"에서 바꾸고, 이 기기에 저장한다.
  const [theme, setTheme] = useState(() => localStorage.getItem('audivia.theme') || 'light');
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('audivia.theme', theme);
  }, [theme]);
  // 화면 낭독기용 알림 문장(aria-live). 원칙 99쪽: 화면이 바뀌면 문장으로 알린다.
  const [announcement, setAnnouncement] = useState('');

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(caption));
  }, [caption]);

  const announce = (text: string) => {
    setAnnouncement('');
    setTimeout(() => setAnnouncement(text), 30);
  };

  const value: AppStateValue = {
    mode,
    setMode,
    hearing: mode === 'hearing',
    theme,
    setTheme,
    caption,
    updateCaption: (patch) => setCaption((c) => ({ ...c, ...patch })),
    resetCaption: () => setCaption(DEFAULT_CAPTION),
    announce,
  };

  return (
    <AppContext.Provider value={value}>
      {children}
      <div className="sr-only" aria-live="polite" role="status">
        {announcement}
      </div>
    </AppContext.Provider>
  );
}

export const useAppState = () => {
  const value = useContext(AppContext);
  if (!value) throw new Error('useAppState는 AppStateProvider 안에서만 쓸 수 있습니다');
  return value;
};
