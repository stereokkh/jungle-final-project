import { useState } from 'react';
import { useAppState } from '../AppState';
import type { Video } from '../types';
import { NO_CAPTIONS, NO_DESCRIPTION, useMarks } from './AiMark';

/** 켠 지원에 맞는 영상인지. 청각 지원이면 "AI 자막 없음", 시각 지원이면 "AI 해설 없음" 영상이 맞지 않는다 */
export function useFits() {
  const { hearing, visual } = useAppState();
  const marksOf = useMarks();
  return (video: Video) => {
    const marks = marksOf(video);
    return !(hearing && marks.includes(NO_CAPTIONS)) && !(visual && marks.includes(NO_DESCRIPTION));
  };
}

/** 영상 목록에서 맞지 않는 영상을 숨긴다. show로 거르고, 목록 끝에 note(거르기 전 목록)를 놓는다.
 *  모두 숨겨 목록이 비면 왜 비었는지도 적는다.
 *  원래 자막이 박힌 영상도 숨을 수 있어서, 몇 개를 숨겼는지 알리고 다시 볼 수 있게 한다 */
export function useSupportFilter() {
  const { hearing, visual } = useAppState();
  const [all, setAll] = useState(false);
  const fits = useFits();
  const show = (video: Video) => all || fits(video);
  const note = (before: Video[]) => {
    const n = before.filter((v) => !fits(v)).length;
    if (n === 0) return null;
    const need = hearing && visual ? '음성 해설과 자막이 모두' : visual ? '음성 해설이' : '자막이';
    return (
      <p className="support-note muted">
        {n === before.length && !all && `이 목록에는 ${need} 있는 영상이 없습니다. `}
        켠 지원에 맞지 않는 영상 {n}개{all ? '도 함께 보여 줍니다.' : '를 숨겼습니다.'}{' '}
        <button type="button" className="btn outline" onClick={() => setAll(!all)}>
          {all ? '숨기기' : '모두 보기'}
        </button>
      </p>
    );
  };
  return { show, note };
}
