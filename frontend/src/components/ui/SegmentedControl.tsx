import { useId } from 'react'

/** A few choices shown side by side as one radio group, the height of a field. */
export function SegmentedControl<V extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: V
  options: { value: V; label: string }[]
  onChange: (value: V) => void
}) {
  const name = useId()
  return (
    <fieldset className="min-w-0">
      <legend className="block text-sm font-medium text-slate-700">{label}</legend>
      <div className="mt-1 flex w-full rounded-md border border-slate-300 bg-slate-100 p-0.5 shadow-sm">
        {options.map((o) => (
          <label
            key={o.value}
            className={`has-[:focus-visible]:outline-brand-600 flex-1 cursor-pointer rounded px-3 py-1.5 text-center text-sm font-medium whitespace-nowrap transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 ${
              value === o.value
                ? 'text-brand-900 bg-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <input
              type="radio"
              name={name}
              value={o.value}
              checked={value === o.value}
              onChange={() => onChange(o.value)}
              className="sr-only"
            />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
