import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import type { AutoAi, UploadDefaults } from './types';

// 시각 지원과 청각 지원은 따로 켠다. 둘 다 켤 수도 있다(저시력이면서 난청인 사람). 둘 다 끄면 기본이다
export interface Support {
  visual: boolean;
  hearing: boolean;
}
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
  lightBox?: boolean; // 어두운 글자라 검은 자막 바탕에서 안 읽힌다. 고르면 바탕을 흰색으로 바꾼다
}

// 자막 설정 패널(와이어프레임 117~120쪽)의 값. "이 기기에만 저장"이라 localStorage에 둔다.
const reduceMotion =
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export const DEFAULT_CAPTION: CaptionSettings = {
  fontScale: 100, // 50~200 (%). 100보다 작게 줄일 수도 있다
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
  { key: 'black', name: '검정', css: '#000000', lightBox: true },
  { key: 'yellow', name: '노랑', css: '#ffeb3b' },
  { key: 'green', name: '초록', css: '#00e676' },
  { key: 'cyan', name: '하늘', css: '#00e5ff' },
  { key: 'blue', name: '파랑', css: '#2962ff', lightBox: true },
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

// 구독·보관함·시청 기록과 일반 설정. [백엔드 연결] 로그인이 생기면 서버에 저장할 자리. 지금은 이 기기에만 저장한다.
export interface Library {
  subs: number[]; // 채널 id
  saved: string[]; // 영상 id, 최근에 넣은 것이 앞
  liked: string[];
  history: { id: string; at: string }[];
  keepHistory: boolean;
  seekSec: number;
  upload: UploadDefaults;
}
export const SEEK_STEPS = [5, 10, 15, 30];
const HISTORY_MAX = 100;
const LIBRARY_KEY = 'audivia.library';
// 처음 구독은 알림 예시에 나오는 채널과 맞췄다(느린여행, 소리공방, 손말 채널)
const DEFAULT_LIBRARY: Library = { subs: [2, 3, 4], saved: [], liked: [], history: [], keepHistory: true, seekSec: 10, upload: { captions: true, description: true, review: true } };

const STORAGE_KEY = 'audivia.captionSettings';
const SUPPORT_KEY = 'audivia.mode'; // basic | visual | hearing | both

interface AppStateValue {
  visual: boolean;
  hearing: boolean;
  setSupport: (patch: Partial<Support>) => void;
  theme: string; // 저장된 값을 거르지 않고 그대로 쓰므로 Theme이 아니라 글자다
  setTheme: (theme: Theme) => void;
  caption: CaptionSettings;
  updateCaption: (patch: Partial<CaptionSettings>) => void;
  resetCaption: () => void;
  library: Library;
  updateLibrary: (patch: Partial<Library>) => void;
  toggleIn: (key: 'subs' | 'saved' | 'liked', id: number | string) => void;
  watched: (videoId: string) => void;
  announce: (text: string) => void;
  uploadedAuto: AutoAi; // 방금 올린 영상에서 AI로 만들기로 고른 것. 끈 것은 없이 올라간다
  setUploadedAuto: (auto: AutoAi) => void;
}

const AppContext = createContext<AppStateValue | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  // 지원 상태: 시각·청각을 따로 켜고 끈다 (상단 바 접근성 옆 버튼, 빠른 설정)
  // 고른 값은 이 기기에 저장한다. 저장된 값이 없거나 모르는 값이면 청각 지원으로 시작한다.
  const [support, setSupport] = useState<Support>(() => {
    const saved = localStorage.getItem(SUPPORT_KEY) ?? '';
    return { visual: saved === 'visual' || saved === 'both', hearing: saved !== 'basic' && saved !== 'visual' };
  });
  useEffect(() => {
    const { visual, hearing } = support;
    localStorage.setItem(SUPPORT_KEY, visual && hearing ? 'both' : visual ? 'visual' : hearing ? 'hearing' : 'basic');
  }, [support]);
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
  const [library, setLibrary] = useState<Library>(() => {
    try {
      return { ...DEFAULT_LIBRARY, ...JSON.parse(localStorage.getItem(LIBRARY_KEY) || '{}') };
    } catch {
      return DEFAULT_LIBRARY;
    }
  });
  useEffect(() => {
    localStorage.setItem(LIBRARY_KEY, JSON.stringify(library));
  }, [library]);
  const toggleIn: AppStateValue['toggleIn'] = (key, id) =>
    setLibrary((l) => {
      const list: (number | string)[] = l[key];
      return { ...l, [key]: list.includes(id) ? list.filter((x) => x !== id) : [id, ...list] };
    });
  // 같은 영상을 다시 보면 맨 앞으로 옮긴다
  const watched = useCallback(
    (id: string) =>
      setLibrary((l) =>
        l.keepHistory ? { ...l, history: [{ id, at: new Date().toISOString() }, ...l.history.filter((h) => h.id !== id)].slice(0, HISTORY_MAX) } : l,
      ),
    [],
  );
  const [uploadedAuto, setUploadedAuto] = useState<AutoAi>({ captions: true, description: true });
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
    ...support,
    setSupport: (patch) => setSupport((s) => ({ ...s, ...patch })),
    theme,
    setTheme,
    caption,
    updateCaption: (patch) => setCaption((c) => ({ ...c, ...patch })),
    resetCaption: () => setCaption(DEFAULT_CAPTION),
    library,
    updateLibrary: (patch) => setLibrary((l) => ({ ...l, ...patch })),
    toggleIn,
    watched,
    announce,
    uploadedAuto,
    setUploadedAuto,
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
