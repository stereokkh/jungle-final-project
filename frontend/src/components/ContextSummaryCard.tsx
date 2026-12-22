/**
 * AI 최근 대화 요약 카드 (라이브 전용). 방송 중간에 들어온 사람에게 방금 무슨 대화가 있었는지 알려 준다.
 * 들어온 직후 잠깐만 보이고 사라진다(시간은 LivePage의 SUMMARY_MS). 목소리로 읽는 동안에도 보인다. 대화를 계속 요약해 주는 카드가 아니다.
 * [AI 연결] 들어온 시점의 요약 글을 AI가 보내 준다. 화면은 받은 글을 그리기만 한다.
 */
export default function ContextSummaryCard({ text, when }: { text: string; when: string }) {
  return (
    <div className="summary-card">
      <strong>AI 요약 · 최근 대화 ({when})</strong>
      <p>{text}</p>
    </div>
  );
}
