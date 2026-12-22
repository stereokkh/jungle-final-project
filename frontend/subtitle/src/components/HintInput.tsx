/**
 * 안내 글자가 있는 한 줄 입력칸(검색, 채팅, 답변).
 * placeholder를 쓰면 윈도우에 이름과 도움말이 같은 글자로 넘어가 "검색, 편집, 검색"처럼 두 번 읽힌다.
 * 그래서 이름은 aria-label 하나만 두고, 안내 글자는 낭독기에서 뺀 채 화면에만 겹쳐 보인다.
 */
export default function HintInput({ hint, value, onChange }: { hint: string; value: string; onChange: (value: string) => void }) {
  return (
    <span className="hint-input">
      <input type="text" aria-label={hint} value={value} onChange={(e) => onChange(e.target.value)} />
      {!value && (
        <span className="hint-text" aria-hidden="true">
          {hint}
        </span>
      )}
    </span>
  );
}
