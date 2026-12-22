import type { VideoTracks } from './types';

// I1(영상 정보)의 숫자와 시각을 화면 글자로 바꾼다. 값이 없으면(공개 전 null) 빈 글자를 돌려준다.

const MIN = 60000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

/** 120000 → "조회수 12만회", 34000 → "조회수 3.4만회", 1200 → "조회수 1.2천회" */
export const viewText = (n: number | null | undefined) => {
  if (n == null) return '';
  const [unit, name]: [number, string] = n >= 1e8 ? [1e8, '억'] : n >= 1e4 ? [1e4, '만'] : n >= 1e3 ? [1e3, '천'] : [1, ''];
  const v = n / unit;
  // 10 이상은 정수로, 그보다 작으면 소수 한 자리까지. 실제보다 크게 보이지 않게 버린다
  return `조회수 ${v >= 10 ? Math.floor(v) : Math.floor((n * 10) / unit) / 10}${name}회`;
};

/** ISO 시각 → "방금", "2시간 전", "3일 전", "1주 전", "6개월 전", "1년 전" */
export const agoText = (iso: string | null | undefined, now = Date.now()) => {
  if (!iso) return '';
  const ms = now - new Date(iso).getTime();
  const day = Math.floor(ms / DAY);
  if (ms < MIN) return '방금';
  if (ms < HOUR) return `${Math.floor(ms / MIN)}분 전`;
  if (day < 1) return `${Math.floor(ms / HOUR)}시간 전`;
  if (day < 7) return `${day}일 전`;
  if (day < 30) return `${Math.floor(day / 7)}주 전`;
  if (day < 365) return `${Math.min(11, Math.floor(day / 30))}개월 전`;
  return `${Math.floor(day / 365)}년 전`;
};

/** 754000 → "12:34", 3612000 → "1:00:12" */
export const durationText = (ms: number | null | undefined) => {
  if (ms == null) return '';
  const s = Math.floor(ms / 1000);
  const two = (n: number) => String(n).padStart(2, '0');
  const h = Math.floor(s / 3600);
  const m = Math.floor(s / 60) % 60;
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
};

/** 음성 해설(description)·자막(captions)은 만들기가 끝났을 때(done)만 "있음"이다 */
export const hasTrack = (video: { tracks?: VideoTracks }, kind: keyof VideoTracks) => video.tracks?.[kind] === 'done';
