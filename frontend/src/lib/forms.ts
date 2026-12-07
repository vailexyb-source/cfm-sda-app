// Shared form rules. Zod messages are i18n keys under "validation.", translated on display.
import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'
import { z } from 'zod'

import { ApiProblem } from '../api/client'
import { todayIso } from './format'

export const required = (max: number) =>
  z.string().trim().min(1, 'validation.required').max(max, 'validation.tooLong')

export const optional = (max: number) => z.string().trim().max(max, 'validation.tooLong')

/** The server normalises the number (0712 345 678 → +255712345678); this only screens typos. */
export const optionalPhone = z
  .string()
  .trim()
  .refine((v) => v === '' || /^\+?[\d\s()-]{7,30}$/.test(v), 'validation.phone')

export const optionalEmail = z
  .string()
  .trim()
  .refine((v) => v === '' || z.email().safeParse(v).success, 'validation.email')

/** An <input type=date> value that is empty or not after today. */
export const pastDate = z.string().refine((v) => v === '' || v <= todayIso(), 'validation.future')

/** A select holding an id ("" for none) → number | null. */
export const idOrNull = (value: string) => (value === '' ? null : Number(value))

/**
 * Puts the server's field errors (422, loc ["body", field]) on the matching inputs.
 * Returns true when at least one was placed, so the caller can skip a general alert.
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly string[],
): boolean {
  if (!(error instanceof ApiProblem) || error.code !== 'VALIDATION_ERROR') return false
  let placed = false
  for (const item of error.problem.errors ?? []) {
    const [where, field] = item.loc
    if (where === 'body' && typeof field === 'string' && fields.includes(field)) {
      setError(field as Path<T>, { message: 'validation.invalid' })
      placed = true
    }
  }
  return placed
}
