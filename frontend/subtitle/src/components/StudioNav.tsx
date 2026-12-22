import type { NavTarget, Page } from '../types';

/** 스튜디오 왼쪽 메뉴. 아직 화면이 없는 칸은 눌러도 이동하지 않고 낭독기가 "사용할 수 없음"으로 읽는다(aria-disabled). */
const ITEMS: ({ k: Page; t: string; count?: boolean } | { k: null; t: string })[] = [
  { k: 'studio-dash', t: '대시보드' },
  { k: null, t: '콘텐츠' },
  { k: 'studio-review', t: '자막·해설 검수', count: true },
  { k: 'studio-live', t: '라이브' },
  { k: null, t: '후원·수익' },
  { k: null, t: '분석' },
  { k: null, t: '설정' },
];

interface Props {
  current: Page;
  onNav: (to: NavTarget) => void;
  reviewCount?: number;
}

export default function StudioNav({ current, onNav, reviewCount = 0 }: Props) {
  return (
    <nav className="studio-nav" aria-label="스튜디오 메뉴">
      <div className="avatar" aria-hidden="true">
        집
      </div>
      <strong>집밥연구소</strong>
      {ITEMS.map((it) =>
        it.k ? (
          <button
            key={it.t}
            type="button"
            className={current === it.k ? 'on' : ''}
            aria-current={current === it.k ? 'page' : undefined}
            onClick={() => onNav(it.k)}
          >
            {it.t}
            {it.count && reviewCount > 0 && <span className="count">{reviewCount}</span>}
          </button>
        ) : (
          <button key={it.t} type="button" className="soon" aria-disabled="true">
            {it.t}
          </button>
        ),
      )}
      <button type="button" className="muted back" onClick={() => onNav('home')}>
        <span aria-hidden="true">← </span>시청 화면으로
      </button>
    </nav>
  );
}
