import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import type { DescribeLine, LayoutCommand, TimedCue, TranscriptSide } from '../types';
import { formatCue } from './CaptionLine';
import { fmt, spoken } from './ControlBar';

// v2: 처음 자리를 '영상 오른쪽 검은 여백'으로 바꿔서, 예전에 저장된 자리(영상을 가리던 자리)는 버린다
const LAYOUT_KEY = 'audivia.transcriptLayout.v2'; // { pos: {x, y}, size: {w, h} }
const READ_KEY = 'audivia.transcriptRead'; // 대본 읽어 주기 켬/끔 ('off'만 저장)

interface Pos {
  x: number;
  y: number;
}
interface SavedLayout {
  pos?: Pos;
  size?: { w: number; h: number };
}

function loadLayout(): SavedLayout {
  try {
    return JSON.parse(localStorage.getItem(LAYOUT_KEY) ?? 'null') || {};
  } catch {
    return {};
  }
}
function saveLayout(patch: SavedLayout) {
  localStorage.setItem(LAYOUT_KEY, JSON.stringify({ ...loadLayout(), ...patch }));
}

/**
 * 대본 패널 (43·74쪽). 지금 위치 줄이 노랗게 표시되고, 줄을 누르면 그 시각으로 이동.
 * - 옮기기: 제목 줄을 끌기 (제목 줄은 Tab으로 선택되지 않음. 키보드는 컨트롤 바 ▭ 메뉴로)
 * - 크기: 오른쪽 아래 모서리를 끌기 (CSS resize)
 * - 또는 컨트롤 바 ▭ 버튼 메뉴로 위치(왼쪽 위·오른쪽 위)와 크기(작게·보통·크게)를 고름
 */
// 배치 메뉴(컨트롤 바 ▭)의 크기 3단: 가로 px, 세로는 영상 칸 높이 대비 비율
export const SIZES: Record<'small' | 'medium' | 'large', [number, number]> = { small: [280, 0.4], medium: [340, 0.6], large: [460, 0.8] };
const GAP = 16;
const BAR_H = 110; // 아래 재생바·버튼 자리 (대본 창이 가리지 않게)

// 영상(16:9)은 플레이어 칸 왼쪽에 붙고, 남는 오른쪽은 검은 여백이다
function videoBox(box: HTMLElement) {
  const W = box.clientWidth;
  const H = box.clientHeight;
  return { W, H, videoW: Math.min(W, (H * 16) / 9) };
}

// 처음 자리: 오른쪽 검은 여백이 대본 창(최소 240px)을 넣을 만큼 넓으면 거기에 꽉 채워 둔다.
// 좁으면(노트북 세로 화면 등) 예전처럼 영상 오른쪽 위에 겹쳐 둔다.
function placeInMargin(p: HTMLElement): Pos | null {
  if (!p.parentElement) return null;
  const { W, H, videoW } = videoBox(p.parentElement);
  const free = W - videoW - 2 * GAP;
  if (free < 240) return null;
  p.style.width = `${Math.min(free, 460)}px`;
  p.style.height = `${H - BAR_H - GAP}px`;
  return { x: videoW + GAP, y: GAP };
}

interface Props {
  cues: TimedCue[];
  describeLines: DescribeLine[];
  nowMs: number;
  playing: boolean;
  onSeek: (ms: number) => void;
  command: LayoutCommand | null;
  onSide?: (side: TranscriptSide) => void;
  onAnnounce?: (text: string) => void;
}

export default function Transcript({ cues, describeLines, nowMs, playing, onSeek, command, onSide, onAnnounce }: Props) {
  const rows = [
    ...cues.map((c) => {
      const { tag, body } = formatCue(c);
      return { key: `c${c.id}`, startMs: c.startMs, text: tag ? `${c.speaker}: ${body}` : body };
    }),
    ...describeLines.map((d, i) => ({ key: `d${i}`, startMs: d.startMs, text: `[해설] ${d.text}` })),
  ].sort((a, b) => a.startMs - b.startMs);

  // 지금 줄 = 시작 시각이 nowMs 이하인 마지막 줄
  const current = [...rows].reverse().find((r) => r.startMs <= nowMs)?.key;
  const curIdx = Math.max(0, rows.findIndex((r) => r.key === current));
  // 키보드 초점은 목록 안에서 한 줄만 받는다(roving tabindex).
  // Tab으로 들어오면 "지금 줄"에 바로 닿고, 줄 사이는 ↑↓로 옮긴다.
  const [focusIdx, setFocusIdx] = useState<number | null>(null); // null = 지금 줄을 따라감
  const tabIdx = focusIdx ?? curIdx;
  // 낭독기용 줄 상태: 지금 줄 기준으로 지난 줄 / 지금 재생 중 / 바로 다음 줄 / 뒤에 나올 줄
  const panelRef = useRef<HTMLElement>(null);
  const listRef = useRef<HTMLOListElement>(null);
  const drag = useRef<{ dx: number; dy: number } | null>(null);
  // 위치·크기를 이 기기에 저장해 새로고침 뒤에도 그대로 연다
  const saved = useRef(loadLayout()).current;
  const [pos, setPos] = useState<Pos | null>(saved.pos ?? null); // null이면 CSS 기본 위치(오른쪽 위)

  // 처음 열 때: 저장된 크기를 넣고, 영상 칸이 작아졌으면 안쪽으로 당긴다
  useEffect(() => {
    const p = panelRef.current;
    if (!p) return;
    if (saved.size) {
      p.style.width = `${saved.size.w}px`;
      p.style.height = `${saved.size.h}px`;
    }
    if (saved.pos) setPos(clamp(saved.pos.x, saved.pos.y));
    else setPos(placeInMargin(p)); // 처음 여는 사람: 영상을 가리지 않는 오른쪽 여백에
    // 모서리로 크기를 바꾸면 ResizeObserver가 알려 준다
    const ro = new ResizeObserver(() => {
      if (!p.style.width) return; // 사용자가 아직 크기를 안 바꿨으면 저장하지 않음
      saveLayout({ size: { w: p.offsetWidth, h: p.offsetHeight } });
    });
    ro.observe(p);
    return () => ro.disconnect();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (pos) saveLayout({ pos });
  }, [pos]);

  useEffect(() => {
    listRef.current?.querySelector('.now')?.scrollIntoView({ block: 'nearest' });
  }, [current]);

  // 대본 읽어 주기: 재생 중에 새 줄이 시작되면 그 줄을 낭독기 알림(aria-live)으로 넘긴다.
  // 줄 버튼은 Tab으로 들어오지 않으므로, 낭독기 사용자는 이 알림으로 대본을 듣는다.
  // 멈춰 있을 때(처음 열 때, 줄을 눌러 이동할 때)는 읽지 않는다 — 줄을 누르면 따로 "이동했습니다"를 알린다.
  const [readOn, setReadOn] = useState(() => localStorage.getItem(READ_KEY) !== 'off');
  useEffect(() => {
    localStorage.setItem(READ_KEY, readOn ? 'on' : 'off');
  }, [readOn]);
  const readUpTo = useRef(nowMs); // 어디까지 읽었는지
  useEffect(() => {
    const from = readUpTo.current;
    readUpTo.current = nowMs;
    // 1초 넘게 건너뛰었거나 뒤로 갔으면 줄·재생바로 이동한 것이므로 지나친 줄을 몰아서 읽지 않는다
    if (!playing || !readOn || nowMs <= from || nowMs - from > 1000) return;
    // 같은 시각에 시작하는 줄(대사 + 해설)이 있어서, 한 줄이 아니라 그사이 시작한 줄을 모두 이어 읽는다
    const started = rows.filter((r) => r.startMs > from && r.startMs <= nowMs);
    if (started.length) onAnnounce?.(started.map((r) => r.text).join(' '));
  }, [nowMs]); // eslint-disable-line react-hooks/exhaustive-deps

  // 영상 칸 밖으로 나가지 않게 자른다
  const clamp = (x: number, y: number): Pos => {
    const p = panelRef.current;
    if (!p?.parentElement) return { x, y };
    const box = p.parentElement.getBoundingClientRect();
    return {
      x: Math.min(Math.max(0, x), box.width - p.offsetWidth),
      y: Math.min(Math.max(0, y), box.height - p.offsetHeight),
    };
  };
  const startPos = () => ({ x: panelRef.current?.offsetLeft ?? 0, y: panelRef.current?.offsetTop ?? 0 });

  // 창이 영상 왼쪽 반에 있는지 오른쪽 반에 있는지 알려 준다 → 자막을 반대쪽 가운데로 비킴
  // 영상 밖(오른쪽 여백)에 있으면 'outside' → 자막은 비킬 필요 없이 영상 가운데 그대로
  useEffect(() => {
    const p = panelRef.current;
    if (!p?.parentElement) return;
    const { W, videoW } = videoBox(p.parentElement);
    if (p.offsetLeft >= videoW - 1) return onSide?.('outside');
    onSide?.(p.offsetLeft + p.offsetWidth / 2 < W / 2 ? 'left' : 'right');
  });

  // 컨트롤 바 ▭ 메뉴에서 온 명령: { type: 'place'|'size'|'reset', value, n }
  useEffect(() => {
    if (!command) return;
    const p = panelRef.current;
    const box = p?.parentElement;
    if (!p || !box) return;
    if (command.type === 'size') {
      const [w, hr] = SIZES[command.value];
      p.style.width = `${w}px`;
      p.style.height = `${Math.round((box.clientHeight - 2 * GAP) * hr)}px`;
      setPos((cur) => clamp(cur?.x ?? p.offsetLeft, cur?.y ?? p.offsetTop));
    } else if (command.type === 'place') {
      const x = command.value === 'left' ? GAP : box.clientWidth - p.offsetWidth - GAP;
      setPos(clamp(x, GAP));
    } else if (command.type === 'reset') {
      localStorage.removeItem(LAYOUT_KEY);
      p.style.width = '';
      p.style.height = '';
      setPos(placeInMargin(p)); // 처음 자리(오른쪽 여백)로. 여백이 좁으면 CSS 기본 자리(오른쪽 위)
    }
  }, [command]); // eslint-disable-line react-hooks/exhaustive-deps

  const onPointerDown = (e: PointerEvent<HTMLElement>) => {
    const s = startPos();
    drag.current = { dx: e.clientX - s.x, dy: e.clientY - s.y };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<HTMLElement>) => {
    if (!drag.current) return;
    setPos(clamp(e.clientX - drag.current.dx, e.clientY - drag.current.dy));
  };
  const onPointerUp = () => (drag.current = null);


  // 목록 키보드: ↑↓ 한 줄, Home/End 처음/끝, N 지금 줄로. ←→는 영상 10초 이동에 그대로 둔다
  const onListKey = (e: KeyboardEvent<HTMLElement>) => {
    const last = rows.length - 1;
    const moves: Record<string, number | undefined> = { ArrowDown: tabIdx + 1, ArrowUp: tabIdx - 1, Home: 0, End: last, n: curIdx };
    const next = moves[e.key];
    if (next === undefined) return;
    e.preventDefault();
    e.stopPropagation();
    const i = Math.min(Math.max(0, next), last);
    setFocusIdx(i);
    listRef.current?.querySelectorAll('button')[i]?.focus();
  };

  return (
    <aside
      ref={panelRef}
      className="transcript"
      aria-label="대본"
      style={pos ? { left: pos.x, top: pos.y, right: 'auto', bottom: 'auto' } : undefined}
    >
      <h3
        className="drag-handle"
        title="끌어서 옮기기"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
      >
        <span aria-hidden="true">⠿</span> 자막 대본
      </h3>
      <div className="transcript-hint-row">
        <p className="transcript-hint">
          재생 시각 {fmt(nowMs)} · 줄을 선택해 이동
        </p>
        <button
          type="button"
          className={`read-toggle ${readOn ? 'on' : ''}`}
          aria-pressed={readOn}
          onClick={() => setReadOn((v) => !v)}
        >
          읽어 주기
        </button>
      </div>
      <ol
        ref={listRef}
        tabIndex={-1} // 크롬은 스크롤되는 칸에 Tab을 멈추게 하므로 직접 뺀다
        onKeyDown={onListKey}
        onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setFocusIdx(null)}
      >
        {rows.map((r, i) => (
          <li key={r.key}>
            <button
              className={r.key === current ? 'now' : ''}
              tabIndex={-1} // Tab으로 들어오지 않는다(마우스로만 줄 이동). 낭독기 사용자는 위 '읽어 주기'로 재생 시간에 맞춰 듣는다
              aria-current={r.key === current ? 'time' : undefined}
              aria-label={`${spoken(r.startMs)}, ${r.text}${i === curIdx ? ', 지금' : ''}`}
              onFocus={() => setFocusIdx(i)}
              onClick={() => {
                onSeek(r.startMs);
                onAnnounce?.(`${spoken(r.startMs)}로 이동했습니다. ${r.text}`);
              }}
            >
              <span className="t">{fmt(r.startMs)}</span> {r.text}
            </button>
          </li>
        ))}
      </ol>
    </aside>
  );
}
