import { useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { MemberPicker, type ChosenMember } from '../members/MemberPicker'
import {
  downloadCertificate,
  useAddCandidate,
  useBaptismEvent,
  useUpdateBaptismEvent,
  type BaptismEvent,
  type BaptismRecord,
} from './api'
import { eventGaps, type EventForm } from './eventForm'
import { EventFields } from './parts'

export function BaptismPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const event = useBaptismEvent(id)
  if (event.isError) return <Alert tone="error">{errorMessage(event.error)}</Alert>
  if (!event.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Detail event={event.data} />
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="text-sm">{children || '—'}</dd>
    </div>
  )
}

/** Downloads a certificate, showing a failure (e.g. no PDF printing on the server). */
export function CertificateButton({ record }: { record: BaptismRecord }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const download = async () => {
    setBusy(true)
    setError(null)
    try {
      await downloadCertificate(record)
    } catch (failure) {
      setError(failure)
    } finally {
      setBusy(false)
    }
  }
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <Button
        variant="secondary"
        disabled={busy}
        aria-label={t('baptisms.certificateFor', { name: record.member_name })}
        onClick={() => void download()}
      >
        {busy ? t('common.wait') : t('baptisms.certificate')}
      </Button>
      {error !== null && <span className="text-xs text-red-700">{errorMessage(error)}</span>}
    </span>
  )
}

function Detail({ event: x }: { event: BaptismEvent }) {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const canReadMembers = useCan('members.read')
  const canPrint = useCan('baptisms.manage')
  const [editing, setEditing] = useState(false)
  const [adding, setAdding] = useState(false)
  const allowed = new Set(x.allowed)

  return (
    <>
      <PageHeader
        title={t('baptisms.titleOne', { date: formatDate(x.event_date) })}
        subtitle={`${x.location} · ${x.officiating_pastor}`}
        actions={
          <>
            {allowed.has('add_candidate') && (
              <Button onClick={() => setAdding(true)}>{t('baptisms.add')}</Button>
            )}
            {allowed.has('edit') && (
              <Button variant="secondary" onClick={() => setEditing(true)}>
                {t('baptisms.edit')}
              </Button>
            )}
          </>
        }
      />
      <p className="mb-4 text-sm">
        <Link to="/baptisms" className="text-brand-700 hover:underline">
          ← {t('baptisms.all')}
        </Link>
      </p>

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <dl className="grid gap-4 sm:grid-cols-3">
          <Row label={t('baptisms.date')}>{formatDate(x.event_date)}</Row>
          <Row label={t('baptisms.location')}>{x.location}</Row>
          <Row label={t('baptisms.pastor')}>{x.officiating_pastor}</Row>
          <Row label={t('baptisms.notes')}>{x.notes}</Row>
          <Row label={t('transfers.recordedBy')}>{x.created_by_name}</Row>
        </dl>
      </section>

      <section className="mt-6 rounded-lg border border-slate-200 bg-white">
        <h2 className="border-b border-slate-100 px-4 py-3 font-semibold">
          {t('baptisms.people', { count: x.baptized })}
        </h2>
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-700">
            <tr>
              <th className="px-3 py-2">{t('baptisms.certificateNo')}</th>
              <th className="px-3 py-2">{t('transfers.member')}</th>
              <th className="px-3 py-2">{t('member.fields.gender')}</th>
              <th className="px-3 py-2">{t('member.fields.date_of_birth')}</th>
              {canPrint && <th className="px-3 py-2" />}
            </tr>
          </thead>
          <tbody>
            {x.records.map((r) => (
              <tr key={r.id} className="border-t border-slate-100">
                <td className="px-3 py-2 font-mono text-xs">{r.certificate_no}</td>
                <td className="px-3 py-2">
                  {canReadMembers ? (
                    <Link to={`/members/${r.member_id}`} className="text-brand-700 hover:underline">
                      {r.member_name}
                    </Link>
                  ) : (
                    r.member_name
                  )}{' '}
                  <span className="font-mono text-xs text-slate-500">{r.member_no}</span>
                </td>
                <td className="px-3 py-2">{label('gender', r.gender)}</td>
                <td className="px-3 py-2">{formatDate(r.date_of_birth)}</td>
                {canPrint && (
                  <td className="px-3 py-2 text-right">
                    <CertificateButton record={r} />
                  </td>
                )}
              </tr>
            ))}
            {x.records.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                  {t('baptisms.nobody')}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </section>

      {editing && <EditDialog event={x} onClose={() => setEditing(false)} />}
      {adding && <AddDialog event={x} onClose={() => setAdding(false)} />}
    </>
  )
}

function EditDialog({ event: x, onClose }: { event: BaptismEvent; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const update = useUpdateBaptismEvent(x.id)
  const notesOnly = x.baptized > 0
  const [form, setForm] = useState<EventForm>({
    date: x.event_date,
    location: x.location,
    pastor: x.officiating_pastor,
    notes: x.notes ?? '',
  })
  const [missing, setMissing] = useState<Set<string>>(new Set())

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = notesOnly ? new Set<string>() : eventGaps(form)
    setMissing(gaps)
    if (gaps.size > 0) return
    const notes = form.notes.trim() || null
    try {
      await update.mutateAsync(
        notesOnly
          ? { notes }
          : {
              event_date: form.date,
              location: form.location.trim(),
              officiating_pastor: form.pastor.trim(),
              notes,
            },
      )
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('baptisms.edit')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        {notesOnly && <p className="text-sm text-slate-700">{t('baptisms.notesOnly')}</p>}
        <EventFields form={form} setForm={setForm} missing={missing} notesOnly={notesOnly} />
        {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={update.isPending}>
            {update.isPending ? t('common.wait') : t('common.save')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function AddDialog({ event: x, onClose }: { event: BaptismEvent; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const add = useAddCandidate(x.id)
  const [newPerson, setNewPerson] = useState(true)
  const [member, setMember] = useState<ChosenMember | null>(null)
  const [person, setPerson] = useState({ first: '', middle: '', last: '', gender: '', born: '' })
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)
  const set = (field: keyof typeof person) => (e: { target: { value: string } }) =>
    setPerson({ ...person, [field]: e.target.value })

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = new Set<string>()
    if (newPerson) {
      if (!person.first.trim()) gaps.add('first')
      if (!person.last.trim()) gaps.add('last')
      if (!person.gender) gaps.add('gender')
    } else if (!member) gaps.add('member')
    setMissing(gaps)
    if (gaps.size > 0) return
    try {
      await add.mutateAsync(
        newPerson
          ? {
              new_member: {
                first_name: person.first.trim(),
                middle_name: person.middle.trim() || null,
                last_name: person.last.trim(),
                gender: person.gender as 'M' | 'F',
                date_of_birth: person.born || null,
                membership_status: 'ACTIVE',
              },
            }
          : { member_id: member!.id },
      )
      onClose()
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={t('baptisms.add')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <fieldset>
          <legend className="text-sm font-medium text-slate-700">{t('transfers.who')}</legend>
          <div className="mt-1 flex gap-4 text-sm">
            <label className="flex items-center gap-2">
              <input type="radio" checked={newPerson} onChange={() => setNewPerson(true)} />
              {t('transfers.newPerson')}
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" checked={!newPerson} onChange={() => setNewPerson(false)} />
              {t('transfers.knownPerson')}
            </label>
          </div>
        </fieldset>
        {newPerson ? (
          <div className="grid grid-cols-2 gap-3">
            <TextField
              label={t('member.fields.first_name')}
              value={person.first}
              error={need('first')}
              onChange={set('first')}
            />
            <TextField
              label={t('member.fields.middle_name')}
              value={person.middle}
              onChange={set('middle')}
            />
            <TextField
              label={t('member.fields.last_name')}
              value={person.last}
              error={need('last')}
              onChange={set('last')}
            />
            <Select
              label={t('member.fields.gender')}
              placeholder={t('common.choose')}
              value={person.gender}
              error={need('gender')}
              onChange={set('gender')}
              options={[
                { value: 'F', label: t('enums.gender.F') },
                { value: 'M', label: t('enums.gender.M') },
              ]}
            />
            <TextField
              label={t('member.fields.date_of_birth')}
              type="date"
              max={x.event_date}
              value={person.born}
              onChange={set('born')}
            />
          </div>
        ) : (
          <MemberPicker
            label={t('transfers.member')}
            value={member}
            error={need('member')}
            statuses={['NON_MEMBER', 'INACTIVE', 'REMOVED']}
            hint={t('baptisms.knownHint')}
            onChange={setMember}
          />
        )}
        <p className="text-xs text-slate-600">
          {t('baptisms.addHint', {
            date: formatDate(x.event_date),
            place: x.location,
            pastor: x.officiating_pastor,
          })}
        </p>
        {add.isError && <Alert tone="error">{errorMessage(add.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={add.isPending}>
            {add.isPending ? t('common.wait') : t('baptisms.addButton')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
