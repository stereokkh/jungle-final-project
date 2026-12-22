import { useState } from 'react';
import type { DescribeLine } from '../types';

interface Props {
  line?: Pick<DescribeLine, 'text' | 'long'>;
  onOff: () => void;
  title?: string;
}

/**
 * 음성 해설(AD) 카드 (와이어프레임 39·55·66쪽).
 * 실제 서비스는 이 글을 목소리로 대사 사이에 읽는다. 와이어프레임에서는 글자로만 보여 준다.
 * (목소리 재생·해설 생성은 시각 지원 담당 파트)
 */
export default function DescriptionCard({ line, onOff, title = '음성 해설 중 · 대사 사이에 읽어 줍니다' }: Props) {
  const [detail, setDetail] = useState(false);

  return (
    <div className="ad-card" role="region" aria-label="음성 해설">
      <strong>{title}</strong>
      <p>{line ? (detail && line.long ? line.long : line.text) : '다음 해설을 기다리는 중 (대사 사이 빈틈에 나옵니다)'}</p>
      <div className="row">
        <button className={`pill ${!detail ? 'on' : ''}`} aria-label="짧게" aria-pressed={!detail} onClick={() => setDetail(false)}>
          짧게{!detail && ' (지금)'}
        </button>
        <button className={`pill ${detail ? 'on' : ''}`} aria-label="자세히" aria-pressed={detail} onClick={() => setDetail(true)}>
          자세히{detail && ' (지금)'}
        </button>
        <button className="pill" onClick={onOff}>
          해설 끄기
        </button>
        <span className="muted small">해설 볼륨 80%</span>
      </div>
    </div>
  );
}
