import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useCan } from '../../auth/context'
import { PageHeader } from '../../components/layout/PageHeader'
import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { FilterBar, FilterCheckbox } from '../../components/ui/FilterBar'
import { SegmentedControl } from '../../components/ui/SegmentedControl'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { formatDate, todayIso } from '../../lib/format'
import { useEnumLabel } from '../members/labels'
import { MemberPicker, type ChosenMember } from '../members/MemberPicker'
import { churchName, useCreateTransfer, useTransfers, type Church, type Direction } from './api'
import { ChurchPicker, TransferStatusPill } from './parts'

/** Uhamisho: transfers in and out (BR-TRF-01..07). */
export function TransfersPage() {
  const { t } = useTranslation()
  const label = useEnumLabel()
  const errorMessage = useErrorMessage()
  const canManage = useCan('transfers.manage')
  const [direction, setDirection] = useState<Direction | ''>('')
  const [openOnly, setOpenOnly] = useState(true)
  const [creating, setCreating] = useState<Direction | null>(null)
  const transfers = useTransfers({ direction: direction || undefined, open_only: openOnly })

  return (
    <>
      <PageHeader
        title={t('transfers.title')}
        subtitle={t('transfers.explain')}
        actions={
          canManage && (
            <>
              <Button onClick={() => setCreating('OUT')}>{t('transfers.newOut')}</Button>
              <Button variant="secondary" onClick={() => setCreating('IN')}>
                {t('transfers.newIn')}
              </Button>
            </>
          )
        }
      />
      {creating && <NewTransferDialog direction={creating} onClose={() => setCreating(null)} />}
      <FilterBar columns="lg:grid-cols-[minmax(18rem,26rem)_auto]">
        <SegmentedControl<Direction | ''>
          label={t('transfers.direction')}
          value={direction}
          onChange={setDirection}
          options={[
            { value: '', label: t('common.all') },
            { value: 'OUT', label: label('direction', 'OUT') },
            { value: 'IN', label: label('direction', 'IN') },
          ]}
        />
        <div className="lg:justify-self-start">
          <FilterCheckbox
            label={t('transfers.openOnly')}
            checked={openOnly}
            onChange={setOpenOnly}
          />
        </div>
      </FilterBar>
      {transfers.isError && <Alert tone="error">{errorMessage(transfers.error)}</Alert>}
      {transfers.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="px-3 py-2">{t('transfers.member')}</th>
                <th className="px-3 py-2">{t('transfers.direction')}</th>
                <th className="px-3 py-2">{t('transfers.otherChurch')}</th>
                <th className="px-3 py-2">{t('transfers.requestDate')}</th>
                <th className="px-3 py-2">{t('transfers.status')}</th>
                <th className="px-3 py-2">{t('transfers.letterNo')}</th>
              </tr>
            </thead>
            <tbody>
              {transfers.data.map((x) => (
                <tr key={x.id} className="border-t border-slate-100">
                  <td className="px-3 py-2">
                    <Link
                      to={`/transfers/${x.id}`}
                      className="text-brand-700 font-medium underline"
                    >
                      {x.member_name}
                    </Link>{' '}
                    <span className="font-mono text-xs text-slate-500">{x.member_no}</span>
                  </td>
                  <td className="px-3 py-2">{label('direction', x.direction)}</td>
                  <td className="px-3 py-2">{churchName(x.other_church)}</td>
                  <td className="px-3 py-2">{formatDate(x.request_date)}</td>
                  <td className="px-3 py-2">
                    <TransferStatusPill status={x.status} />
                  </td>
                  <td className="px-3 py-2 font-mono text-xs">{x.letter_no}</td>
                </tr>
              ))}
              {transfers.data.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                    {t('transfers.none')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function NewTransferDialog({ direction, onClose }: { direction: Direction; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const create = useCreateTransfer()
  const out = direction === 'OUT'
  const [newPerson, setNewPerson] = useState(!out)
  const [member, setMember] = useState<ChosenMember | null>(null)
  const [person, setPerson] = useState({ first: '', last: '', gender: '' })
  const [church, setChurch] = useState<Church | null>(null)
  const [form, setForm] = useState({ date: todayIso(), reason: '' })
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = new Set<string>()
    if (newPerson) {
      if (!person.first.trim()) gaps.add('first')
      if (!person.last.trim()) gaps.add('last')
      if (!person.gender) gaps.add('gender')
    } else if (!member) gaps.add('member')
    if (!church) gaps.add('church')
    if (!form.date) gaps.add('date')
    setMissing(gaps)
    if (gaps.size > 0 || !church) return
    const common = {
      other_church_id: church.id,
      request_date: form.date,
      reason: form.reason.trim() || null,
      notes: null,
    }
    try {
      const made = out
        ? await create.mutateAsync({
            direction: 'OUT',
            body: { ...common, member_id: member!.id },
          })
        : await create.mutateAsync({
            direction: 'IN',
            body: newPerson
              ? {
                  ...common,
                  new_member: {
                    first_name: person.first.trim(),
                    last_name: person.last.trim(),
                    gender: person.gender as 'M' | 'F',
                    membership_status: 'NON_MEMBER',
                  },
                }
              : { ...common, member_id: member!.id },
          })
      onClose()
      void navigate(`/transfers/${made.id}`)
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={out ? t('transfers.newOut') : t('transfers.newIn')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        {!out && (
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
        )}
        {newPerson ? (
          <div className="grid grid-cols-2 gap-3">
            <TextField
              label={t('member.fields.first_name')}
              value={person.first}
              error={need('first')}
              onChange={(e) => setPerson({ ...person, first: e.target.value })}
            />
            <TextField
              label={t('member.fields.last_name')}
              value={person.last}
              error={need('last')}
              onChange={(e) => setPerson({ ...person, last: e.target.value })}
            />
            <Select
              label={t('member.fields.gender')}
              placeholder={t('common.choose')}
              value={person.gender}
              error={need('gender')}
              onChange={(e) => setPerson({ ...person, gender: e.target.value })}
              options={[
                { value: 'F', label: t('enums.gender.F') },
                { value: 'M', label: t('enums.gender.M') },
              ]}
            />
          </div>
        ) : (
          <MemberPicker
            label={t('transfers.member')}
            value={member}
            error={need('member')}
            statuses={out ? ['ACTIVE'] : ['NON_MEMBER', 'INACTIVE', 'TRANSFERRED_OUT']}
            hint={out ? undefined : t('transfers.knownHint')}
            onChange={setMember}
          />
        )}
        {!out && newPerson && (
          <p className="text-xs text-slate-600">{t('transfers.newPersonHint')}</p>
        )}
        <ChurchPicker
          label={out ? t('transfers.toChurch') : t('transfers.fromChurch')}
          value={church}
          error={need('church')}
          onChange={setChurch}
        />
        <TextField
          label={t('transfers.requestDate')}
          type="date"
          max={todayIso()}
          value={form.date}
          error={need('date')}
          onChange={(e) => setForm({ ...form, date: e.target.value })}
        />
        <TextArea
          label={t('transfers.reason')}
          maxLength={500}
          value={form.reason}
          onChange={(e) => setForm({ ...form, reason: e.target.value })}
        />
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? t('common.wait') : t('transfers.record')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
