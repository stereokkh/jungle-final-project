/** 비율(%)을 막대로 보인다. text는 막대 끝에 적을 글자(없으면 %) */
export default function Meter({ label, value, text = `${value}%` }: { label: string; value: number; text?: string }) {
  return (
    <div className="meter">
      <span>{label}</span>
      <span className="meter-row">
        <span className="meter-track" role="meter" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} aria-valuetext={text}>
          <span style={{ width: `${value}%` }} />
        </span>
        <b>{text}</b>
      </span>
    </div>
  );
}
