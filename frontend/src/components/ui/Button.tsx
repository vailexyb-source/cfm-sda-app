import type { ButtonHTMLAttributes } from 'react'

type Variant = 'primary' | 'secondary' | 'link'

const VARIANTS: Record<Variant, string> = {
  primary:
    'bg-brand-700 text-white hover:bg-brand-900 disabled:bg-slate-400 px-4 py-2 rounded-md font-medium',
  secondary:
    'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 disabled:text-slate-400 px-4 py-2 rounded-md font-medium',
  link: 'text-brand-700 underline-offset-2 hover:underline disabled:text-slate-400',
}

export function Button({
  variant = 'primary',
  className = '',
  type = 'button',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type={type}
      className={`focus-visible:outline-brand-600 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}
