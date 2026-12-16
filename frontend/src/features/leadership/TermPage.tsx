import { useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, todayIso } from '../../lib/format'
import {
  useAppoint,
  useEndAppointment,
  usePositions,
  useRemoveAppointment,
  useTerm,
  useTermChange,
  useTerms,
  type Appointment,
  type Position,
  type Skipped,
  type TermDetail,
} from './api'
import { MemberPicker, type ChosenMember } from '../members/MemberPicker'
import { ListDownloads } from '../reports/ListReportView'
import { AppointmentDates, TermStatusPill } from './parts'

type Dialogs =
  | { kind: 'edit' }
  | { kind: 'activate' }
  | { kind: 'close' }
  | { kind: 'copy' }
  | { kind: 'appoint'; position: Position }
  | { kind: 'end'; appointment: Appointment }
  | { kind: 'remove'; appointment: Appointment }

interface Group {
  key: string
  name: string
  positions: Position[]
}

export function TermPage() {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const id = Number(useParams().id)
  const term = useTerm(id)
  const positions = usePositions(true)
  if (term.isError) return <Alert tone="error">{errorMessage(term.error)}</Alert>
  if (positions.isError) return <Alert tone="error">{errorMessage(positions.error)}</Alert>
  if (!term.data || !positions.data)
    return <p className="text-sm text-slate-600">{t('common.loading')}</p>
  return <Editor term={term.data} positions={positions.data} />
}

function Editor({ term, positions }: { term: TermDetail; positions: Position[] }) {
  const { t, i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  const canReadMembers = useCan('members.read')
  const [dialog, setDialog] = useState<Dialogs | null>(null)
  const [skipped, setSkipped] = useState<Skipped[] | null>(null)
  const close = () => setDialog(null)
  const allowed = new Set(term.allowed)

  const byPosition = useMemo(() => {
    const map = new Map<number, Appointment[]>()
    for (const a of term.appointments)
      map.set(a.position_id, [...(map.get(a.position_id) ?? []), a])
    return map
  }, [term.appointments])

  // Church offices first, then each department; positions no longer used appear only
  // when someone held them in this term.
  const groups = useMemo(() => {
    const list: Group[] = []
    for (const p of positions) {
      if (!p.is_active && !byPosition.has(p.id)) continue
      const key = p.department_id === null ? 'church' : `d${p.department_id}`
      let group = list.find((g) => g.key === key)
      if (!group) {
        const name =
          p.department_id === null
            ? t('leadership.churchOffices')
            : ((english ? p.department_name_en : p.department_name_sw) ?? '')
        group = { key, name, positions: [] }
        list.push(group)
      }
      group.positions.push(p)
    }
    return list
  }, [positions, byPosition, english, t])

  const holderName = (a: Appointment) =>
    canReadMembers ? (
      <Link to={`/members/${a.member_id}`} className="text-brand-700 hover:underline">
        {a.member_name}
      </Link>
    ) : (
      a.member_name
    )

  const renderPosition = (p: Position) => {
    const held = byPosition.get(p.id) ?? []
    const active = held.filter((a) => a.status === 'ACTIVE')
    const room = p.max_holders === null || active.length < p.max_holders
    const title = english ? p.title_en : p.title_sw
    return (
      <li key={p.id} className="flex flex-wrap items-start justify-between gap-2 py-2">
        <div className="min-w-48">
          <p className="text-sm font-medium">
            {title}
            {!p.is_active && <span className="text-slate-500"> ({t('common.inactive')})</span>}
          </p>
          <ul className="mt-1 space-y-1">
            {held.map((a) => (
              <li
                key={a.id}
                className={`flex flex-wrap items-center gap-x-3 text-sm ${a.status === 'ACTIVE' ? '' : 'text-slate-500'}`}
              >
                <span>{holderName(a)}</span>
                <AppointmentDates a={a} />
                {a.status === 'ACTIVE' && a.member_status !== 'ACTIVE' && (
                  <span className="rounded bg-amber-100 px-1.5 text-xs text-amber-900">
                    {t('leadership.memberNotActive')}
                  </span>
                )}
                {a.allowed.includes('end') && (
                  <Button
                    variant="link"
                    className="text-xs"
                    onClick={() => setDialog({ kind: 'end', appointment: a })}
                  >
                    {t('leadership.stepDown')}
                  </Button>
                )}
                {a.allowed.includes('remove') && (
                  <Button
                    variant="link"
                    className="text-xs"
                    onClick={() => setDialog({ kind: 'remove', appointment: a })}
                  >
                    {t('leadership.remove')}
                  </Button>
                )}
              </li>
            ))}
            {held.length === 0 && (
              <li className="text-sm text-slate-500">{t('leadership.vacant')}</li>
            )}
          </ul>
        </div>
        {allowed.has('appoint') && p.is_active && room && (
          <Button
            variant="secondary"
            className="!px-3 !py-1"
            aria-label={t('leadership.appointTo', { position: title })}
            onClick={() => setDialog({ kind: 'appoint', position: p })}
          >
            {t('leadership.appoint')}
          </Button>
        )}
      </li>
    )
  }

  return (
    <>
      <PageHeader
        title={t('leadership.termName', { year: term.term_year })}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <TermStatusPill status={term.status} />
            <span>
              {formatDate(term.start_date)} – {formatDate(term.end_date)}
            </span>
            {term.election_date && (
              <span>
                · {t('leadership.electionDate')}: {formatDate(term.election_date)}
              </span>
            )}
            {term.board_minute_ref && (
              <span>
                · {t('members.boardMinuteRef')}: {term.board_minute_ref}
              </span>
            )}
          </span>
        }
        actions={
          <>
            <ListDownloads
              source={{ kind: 'leadership', query: { term_id: term.id } }}
              name={`leadership-${term.term_year}`}
            />
            {allowed.has('edit') && (
              <Button variant="secondary" onClick={() => setDialog({ kind: 'edit' })}>
                {t('common.edit')}
              </Button>
            )}
            {allowed.has('copy') && (
              <Button variant="secondary" onClick={() => setDialog({ kind: 'copy' })}>
                {t('leadership.copy')}
              </Button>
            )}
            {allowed.has('activate') && (
              <Button onClick={() => setDialog({ kind: 'activate' })}>
                {t('leadership.activate')}
              </Button>
            )}
            {allowed.has('close') && (
              <Button variant="secondary" onClick={() => setDialog({ kind: 'close' })}>
                {t('leadership.close')}
              </Button>
            )}
          </>
        }
      />
      <p className="mb-4 text-sm">
        <Link to="/leadership" className="text-brand-700 hover:underline">
          ← {t('leadership.allTerms')}
        </Link>
      </p>
      {skipped && skipped.length > 0 && (
        <Alert tone="warning">
          <p>{t('leadership.skippedIntro')}</p>
          <ul className="mt-1 list-disc pl-5">
            {skipped.map((s, i) => (
              <li key={i}>
                {s.member_name} — {english ? s.title_en : s.title_sw}:{' '}
                {t(`leadership.skipReason.${s.reason}`)}
              </li>
            ))}
          </ul>
        </Alert>
      )}

      <div className="mt-4 space-y-4">
        {groups.map((g) => {
          const head = g.positions.find((p) => p.is_head)
          const leader = head && byPosition.get(head.id)?.find((a) => a.status === 'ACTIVE')
          const body = (
            <ul className="divide-y divide-slate-100">{g.positions.map(renderPosition)}</ul>
          )
          return g.key === 'church' ? (
            <section
              key={g.key}
              aria-label={g.name}
              className="rounded-lg border border-slate-200 bg-white p-4"
            >
              <h2 className="mb-2 font-semibold">{g.name}</h2>
              {body}
            </section>
          ) : (
            <details key={g.key} className="rounded-lg border border-slate-200 bg-white p-4">
              <summary className="cursor-pointer font-semibold">
                {g.name}
                <span className="ml-2 text-sm font-normal text-slate-600">
                  {leader ? leader.member_name : t('leadership.noLeader')}
                </span>
              </summary>
              <div className="mt-2">{body}</div>
            </details>
          )
        })}
      </div>

      {dialog?.kind === 'edit' && <EditTermDialog term={term} onClose={close} />}
      {dialog?.kind === 'copy' && (
        <CopyDialog term={term} onClose={close} onCopied={(list) => setSkipped(list)} />
      )}
      {(dialog?.kind === 'activate' || dialog?.kind === 'close') && (
        <TermStepDialog term={term} step={dialog.kind} onClose={close} />
      )}
      {dialog?.kind === 'appoint' && (
        <AppointDialog term={term} position={dialog.position} onClose={close} />
      )}
      {dialog?.kind === 'end' && <EndDialog appointment={dialog.appointment} onClose={close} />}
      {dialog?.kind === 'remove' && (
        <RemoveDialog appointment={dialog.appointment} onClose={close} />
      )}
    </>
  )
}

/** Runs an action, keeps the dialog open with the error on failure. */
function useSubmit(action: () => Promise<unknown>, onDone: () => void) {
  const [failure, setFailure] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    setFailure(null)
    try {
      await action()
      onDone()
    } catch (error) {
      setFailure(error)
    } finally {
      setBusy(false)
    }
  }
  return { run, busy, failure }
}

function Actions({
  busy,
  failure,
  label,
  onClose,
  children,
}: {
  busy: boolean
  failure: unknown
  label: string
  onClose: () => void
  children?: ReactNode
}) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  return (
    <>
      {children}
      {failure !== null && <Alert tone="error">{errorMessage(failure)}</Alert>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button type="submit" disabled={busy}>
          {busy ? t('common.wait') : label}
        </Button>
      </div>
    </>
  )
}

function TermStepDialog({
  term,
  step,
  onClose,
}: {
  term: TermDetail
  step: 'activate' | 'close'
  onClose: () => void
}) {
  const { t } = useTranslation()
  const change = useTermChange(term.id)
  const { run, busy, failure } = useSubmit(() => change.mutateAsync({ action: step }), onClose)
  return (
    <Dialog title={t(`leadership.${step}`)} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          void run()
        }}
      >
        <p className="text-sm text-slate-700">
          {t(`leadership.${step}Explain`, { year: term.term_year })}
        </p>
        <Actions busy={busy} failure={failure} label={t(`leadership.${step}`)} onClose={onClose} />
      </form>
    </Dialog>
  )
}

function EditTermDialog({ term, onClose }: { term: TermDetail; onClose: () => void }) {
  const { t } = useTranslation()
  const change = useTermChange(term.id)
  const draft = term.status === 'DRAFT'
  const [form, setForm] = useState({
    year: String(term.term_year),
    start: term.start_date,
    end: term.end_date,
    election: term.election_date ?? '',
    minute: term.board_minute_ref ?? '',
  })
  const set = (field: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [field]: e.target.value })
  const { run, busy, failure } = useSubmit(
    () =>
      change.mutateAsync({
        action: 'update',
        body: {
          ...(draft
            ? { term_year: Number(form.year), start_date: form.start, end_date: form.end }
            : {}),
          election_date: form.election || null,
          board_minute_ref: form.minute || null,
        },
      }),
    onClose,
  )
  return (
    <Dialog title={t('leadership.editTerm')} onClose={onClose}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={(e: FormEvent) => {
          e.preventDefault()
          void run()
        }}
      >
        {draft && (
          <>
            <TextField
              label={t('leadership.termYear')}
              inputMode="numeric"
              value={form.year}
              onChange={set('year')}
            />
            <div className="grid grid-cols-2 gap-3">
              <TextField
                label={t('leadership.startDate')}
                type="date"
                value={form.start}
                onChange={set('start')}
              />
              <TextField
                label={t('leadership.endDate')}
                type="date"
                value={form.end}
                onChange={set('end')}
              />
            </div>
          </>
        )}
        <TextField
          label={t('leadership.electionDate')}
          type="date"
          value={form.election}
          onChange={set('election')}
        />
        <TextField
          label={t('members.boardMinuteRef')}
          maxLength={60}
          value={form.minute}
          onChange={set('minute')}
        />
        <Actions busy={busy} failure={failure} label={t('common.save')} onClose={onClose} />
      </form>
    </Dialog>
  )
}

function CopyDialog({
  term,
  onClose,
  onCopied,
}: {
  term: TermDetail
  onClose: () => void
  onCopied: (skipped: Skipped[]) => void
}) {
  const { t } = useTranslation()
  const terms = useTerms()
  const change = useTermChange(term.id)
  const sources = (terms.data ?? []).filter((x) => x.id !== term.id)
  const [source, setSource] = useState('')
  const [missing, setMissing] = useState(false)
  const { run, busy, failure } = useSubmit(async () => {
    const result = await change.mutateAsync({ action: 'copy', sourceId: Number(source) })
    onCopied(result.skipped)
  }, onClose)
  return (
    <Dialog title={t('leadership.copy')} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (!source) return setMissing(true)
          void run()
        }}
      >
        <p className="text-sm text-slate-700">{t('leadership.copyExplain')}</p>
        <Select
          label={t('leadership.copyFrom')}
          placeholder={t('common.choose')}
          value={source}
          error={missing ? t('validation.required') : undefined}
          options={sources.map((x) => ({
            value: String(x.id),
            label: t('leadership.termName', { year: x.term_year }),
          }))}
          onChange={(e) => {
            setSource(e.target.value)
            setMissing(false)
          }}
        />
        <Actions busy={busy} failure={failure} label={t('leadership.copy')} onClose={onClose} />
      </form>
    </Dialog>
  )
}

function AppointDialog({
  term,
  position,
  onClose,
}: {
  term: TermDetail
  position: Position
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const appoint = useAppoint(term.id)
  const [member, setMember] = useState<ChosenMember | null>(null)
  const [start, setStart] = useState('')
  const [missing, setMissing] = useState(false)
  const { run, busy, failure } = useSubmit(
    () =>
      appoint.mutateAsync({
        position_id: position.id,
        member_id: member!.id,
        start_date: start || null,
      }),
    onClose,
  )
  const english = i18n.resolvedLanguage === 'en'
  const department = english ? position.department_name_en : position.department_name_sw
  const title = english ? position.title_en : position.title_sw
  return (
    <Dialog title={t('leadership.appointTo', { position: title })} onClose={onClose}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (!member) return setMissing(true)
          void run()
        }}
      >
        {department && <p className="text-sm text-slate-600">{department}</p>}
        <MemberPicker
          label={t('leadership.member')}
          value={member}
          error={missing ? t('validation.required') : undefined}
          onChange={(m) => {
            setMember(m)
            setMissing(false)
          }}
        />
        <TextField
          label={t('leadership.startDate')}
          hint={t(
            term.status === 'DRAFT' ? 'leadership.startHintDraft' : 'leadership.startHintCurrent',
          )}
          type="date"
          min={term.start_date}
          max={term.end_date}
          value={start}
          onChange={(e) => setStart(e.target.value)}
        />
        <Actions busy={busy} failure={failure} label={t('leadership.appoint')} onClose={onClose} />
      </form>
    </Dialog>
  )
}

function EndDialog({ appointment: a, onClose }: { appointment: Appointment; onClose: () => void }) {
  const { t } = useTranslation()
  const end = useEndAppointment()
  const [status, setStatus] = useState<'RESIGNED' | 'REPLACED'>('RESIGNED')
  const [form, setForm] = useState({ date: todayIso(), reason: '', minute: '' })
  const [successor, setSuccessor] = useState<ChosenMember | null>(null)
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const { run, busy, failure } = useSubmit(
    () =>
      end.mutateAsync({
        id: a.id,
        body: {
          status,
          end_date: form.date,
          reason: form.reason.trim(),
          board_minute_ref: form.minute.trim() || null,
          replacement_member_id: status === 'REPLACED' ? successor!.id : null,
        },
      }),
    onClose,
  )
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const gaps = new Set<string>()
    if (!form.date) gaps.add('date')
    if (form.reason.trim().length < 3) gaps.add('reason')
    if (status === 'REPLACED' && !successor) gaps.add('successor')
    setMissing(gaps)
    if (gaps.size === 0) void run()
  }
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)
  return (
    <Dialog title={t('leadership.stepDownTitle', { name: a.member_name })} onClose={onClose}>
      <form noValidate className="space-y-4" onSubmit={submit}>
        <fieldset>
          <legend className="text-sm font-medium text-slate-700">{t('leadership.how')}</legend>
          <div className="mt-1 flex gap-4 text-sm">
            {(['RESIGNED', 'REPLACED'] as const).map((s) => (
              <label key={s} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="how"
                  checked={status === s}
                  onChange={() => setStatus(s)}
                />
                {t(`leadership.how${s}`)}
              </label>
            ))}
          </div>
        </fieldset>
        <TextField
          label={t('leadership.lastDay')}
          hint={status === 'REPLACED' ? t('leadership.lastDayHint') : undefined}
          type="date"
          max={todayIso()}
          value={form.date}
          error={need('date')}
          onChange={(e) => setForm({ ...form, date: e.target.value })}
        />
        {status === 'REPLACED' && (
          <MemberPicker
            label={t('leadership.successor')}
            value={successor}
            error={need('successor')}
            onChange={setSuccessor}
          />
        )}
        <TextArea
          label={t('receipts.reason')}
          maxLength={500}
          value={form.reason}
          error={need('reason')}
          onChange={(e) => setForm({ ...form, reason: e.target.value })}
        />
        <TextField
          label={t('members.boardMinuteRef')}
          maxLength={60}
          value={form.minute}
          onChange={(e) => setForm({ ...form, minute: e.target.value })}
        />
        <Actions busy={busy} failure={failure} label={t('common.save')} onClose={onClose} />
      </form>
    </Dialog>
  )
}

function RemoveDialog({
  appointment: a,
  onClose,
}: {
  appointment: Appointment
  onClose: () => void
}) {
  const { t } = useTranslation()
  const remove = useRemoveAppointment()
  const { run, busy, failure } = useSubmit(() => remove.mutateAsync(a.id), onClose)
  return (
    <Dialog title={t('leadership.remove')} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          void run()
        }}
      >
        <p className="text-sm text-slate-700">
          {t('leadership.removeExplain', { name: a.member_name })}
        </p>
        <Actions busy={busy} failure={failure} label={t('leadership.remove')} onClose={onClose} />
      </form>
    </Dialog>
  )
}
