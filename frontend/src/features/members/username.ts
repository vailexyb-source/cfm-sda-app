/** "Neema Grace Mwakalinga" → "neema.mwakalinga": a username to start from. */
export function suggestUsername(fullName: string): string {
  const parts = fullName
    .normalize('NFKD')
    .toLowerCase()
    .replace(/[^a-z0-9 ]/g, '')
    .split(/\s+/)
    .filter(Boolean)
  if (parts.length === 0) return ''
  return parts.length === 1 ? parts[0] : `${parts[0]}.${parts[parts.length - 1]}`
}
