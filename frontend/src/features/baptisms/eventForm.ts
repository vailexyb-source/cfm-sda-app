// The baptism event form's values and its required fields.

export interface EventForm {
  date: string
  location: string
  pastor: string
  notes: string
}

export function eventGaps(form: EventForm) {
  const gaps = new Set<string>()
  if (!form.date) gaps.add('date')
  if (!form.location.trim()) gaps.add('location')
  if (!form.pastor.trim()) gaps.add('pastor')
  return gaps
}
