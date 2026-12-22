/**
 * AI 최근 대화 요약 카드 (라이브 전용). 자리는 늘 보이고, 쉬는 문맥(대사가 멈춘 구간)에만 글이 채워진다.
 * 방송 처음부터의 요약이 아니라, 방금 오간 대화(최근 몇 마디)만 짧게 담는다.
 * [AI 연결] 쉬는 구간 판정과 요약 글은 모두 AI가 보내 준다. 화면은 받은 글을 그리기만 한다.
 */
export default function ContextSummaryCard({ text, when }: { text: string | null; when?: string }) {
  if (!text) {
    return (
      <div className="summary-card waiting">
        <strong>AI 요약</strong>
        <p>대사가 멈추면 방금 오간 대화가 여기에 나옵니다</p>
      </div>
    );
  }
  return (
    <div className="summary-card" role="status" aria-live="polite">
      <strong>AI 요약 · 최근 대화{when && ` (${when})`}</strong>
      <p>{text}</p>
    </div>
  );
}
