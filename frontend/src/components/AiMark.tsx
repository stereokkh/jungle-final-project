import { useAppState } from '../AppState';
import { STUDIO } from '../data/catalog';
import type { Video } from '../types';

/** 방금 올린 영상이면 올리기 창에서 고른 값(AI로 만들기 / 없이 올리기)을 입힌다. 나머지 영상은 그대로 돌려준다.
 *  [백엔드 연결] 영상 정보(I1)에 이 값이 들어오면 제목으로 비교하는 이 함수는 없앤다. */
export function useUploaded() {
  const { uploadedAuto: auto } = useAppState();
  return <T extends Pick<Video, 'title' | 'tracks' | 'ai_captions'>>(video: T): T =>
    video.title === STUDIO.reviewWaiting.title
      ? { ...video, ai_captions: auto.captions, tracks: { captions: auto.captions ? 'done' : null, description: auto.description ? 'done' : null } }
      : video;
}

export const NO_CAPTIONS = 'AI 자막 없음';
export const NO_DESCRIPTION = 'AI 해설 없음';

/** 영상 제목에 붙는 태그. "AI 자막 없음"은 앱이 만든 자막이 없다는 뜻이다. 영상 화면에 원래 박힌 자막은 있는지 알 수 없다.
 *  tracks가 아예 없는 영상은 정보가 없는 것이라 해설 태그와 "없음"을 붙이지 않는다.
 *  라이브는 장면 해설 대신 AI 요약을 들려주므로 해설 태그를 붙이지 않는다 */
export function useMarks() {
  const uploaded = useUploaded();
  return (video: Pick<Video, 'title' | 'tracks' | 'ai_captions' | 'live'>) => {
    const { tracks, ai_captions, live } = uploaded(video);
    return [
      ai_captions && 'AI 자막',
      tracks && tracks.captions !== 'done' && NO_CAPTIONS,
      tracks && !live && (tracks.description === 'done' ? 'AI 해설' : NO_DESCRIPTION),
    ].filter((m): m is string => Boolean(m));
  };
}

/** 제목 앞에 붙는 표시. 버튼이 아니라 글자라서 Tab이 멈추지 않는다 */
export default function Marks({ marks }: { marks: string[] }) {
  return marks.map((m) => (
    <span key={m}>
      <span className={`ai-mark ${m.endsWith('없음') ? 'missing' : ''}`}>{m}</span>{' '}
    </span>
  ));
}

/** 낭독기가 읽는 제목. 무슨 영상인지 먼저 들리게 표시는 뒤에 붙인다 */
export const spokenTitle = (title: string, marks: string[]) => [title, ...marks].join(', ');
