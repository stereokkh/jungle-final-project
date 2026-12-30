// 여러 값 가운데 하나를 고르는 붙은 버튼
export default function Segments<T extends string | number>({ label, choices, value, onChange }: {
  label: string
  choices: { value: T; label: string }[]
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {choices.map((choice) => (
        <button key={choice.value} type="button" aria-pressed={choice.value === value} onClick={() => onChange(choice.value)}>{choice.label}</button>
      ))}
    </div>
  )
}
