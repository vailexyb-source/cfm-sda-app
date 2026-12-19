import { useId, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

/**
 * A search box with a magnifier. With `onSubmit` it is a search form with a Search button
 * joined to the box; without, it searches as the user types.
 */
export function SearchField({
  label,
  value,
  onChange,
  onSubmit,
  placeholder,
  className = '',
}: {
  label: string
  value: string
  onChange: (value: string) => void
  onSubmit?: () => void
  placeholder?: string
  className?: string
}) {
  const { t } = useTranslation()
  const id = useId()
  const box = (
    <div className="relative flex-1">
      <svg
        aria-hidden="true"
        viewBox="0 0 20 20"
        fill="currentColor"
        className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
      >
        <path
          fillRule="evenodd"
          d="M9 3.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11ZM2 9a7 7 0 1 1 12.45 4.39l3.08 3.08a.75.75 0 1 1-1.06 1.06l-3.08-3.08A7 7 0 0 1 2 9Z"
          clipRule="evenodd"
        />
      </svg>
      <input
        id={id}
        type="search"
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        onChange={(e) => onChange(e.target.value)}
        className={`focus:border-brand-600 focus:ring-brand-600 relative block w-full border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm shadow-sm focus:z-10 focus:ring-1 focus:outline-none ${
          onSubmit ? 'rounded-l-md' : 'rounded-md'
        }`}
      />
    </div>
  )
  const labelEl = (
    <label htmlFor={id} className="block text-sm font-medium text-slate-700">
      {label}
    </label>
  )
  if (!onSubmit) {
    return (
      <div className={className}>
        {labelEl}
        <div className="mt-1">{box}</div>
      </div>
    )
  }
  return (
    <form
      role="search"
      className={className}
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        onSubmit()
      }}
    >
      {labelEl}
      <div className="mt-1 flex">
        {box}
        <button
          type="submit"
          className="focus-visible:outline-brand-600 -ml-px rounded-r-md border border-slate-300 bg-slate-50 px-4 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          {t('common.search')}
        </button>
      </div>
    </form>
  )
}
