import { useId, type SelectHTMLAttributes } from 'react'

export interface Option {
  value: string
  label: string
}

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  options: Option[]
  /** Text of an empty first option ("— choose —"); omit for a required choice. */
  placeholder?: string
  error?: string
}

export function Select({
  label,
  options,
  placeholder,
  error,
  className = '',
  ...select
}: SelectProps) {
  const id = useId()
  const errorId = error ? `${id}-error` : undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <select
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={errorId}
        className={`focus:border-brand-600 focus:ring-brand-600 mt-1 block w-full rounded-md border bg-white px-3 py-2 text-sm shadow-sm focus:ring-1 focus:outline-none ${
          error ? 'border-red-500' : 'border-slate-300'
        }`}
        {...select}
      >
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {error && (
        <p id={errorId} className="mt-1 text-xs text-red-700">
          {error}
        </p>
      )}
    </div>
  )
}
