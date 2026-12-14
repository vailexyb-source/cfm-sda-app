import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { Alert } from '../../components/ui/Alert'
import { Button } from '../../components/ui/Button'
import { Dialog } from '../../components/ui/Dialog'
import { Select } from '../../components/ui/Select'
import { TextArea } from '../../components/ui/TextArea'
import { TextField } from '../../components/ui/TextField'
import { useErrorMessage } from '../../hooks/useErrorMessage'
import { todayIso } from '../../lib/format'
import { useActiveDepartments } from '../leadership/api'
import { useEnumOptions } from '../members/labels'
import { MemberPicker, type ChosenMember } from '../members/MemberPicker'
import {
  ACQUISITION_METHODS,
  CONDITIONS,
  EXPIRY_TYPES,
  HAND_STATUSES,
  useCategories,
  useCreateAsset,
  useDepartmentName,
  useUpdateAsset,
  type Asset,
} from './api'

type Form = {
  name: string
  category: string
  method: string
  acquired: string
  source: string
  cost: string
  quantity: string
  department: string
  location: string
  serial: string
  condition: string
  expiry: string
  expiryType: string
  description: string
  status: string
  note: string
}

function initial(asset: Asset | null): Form {
  return {
    name: asset?.name ?? '',
    category: asset ? String(asset.category.id) : '',
    method: asset?.acquisition_method ?? 'PURCHASE',
    acquired: asset?.acquisition_date ?? '',
    source: asset?.supplier_or_donor ?? '',
    cost: asset?.cost ?? '',
    quantity: String(asset?.quantity ?? 1),
    department: asset?.department ? String(asset.department.id) : '',
    location: asset?.location ?? '',
    serial: asset?.serial_no ?? '',
    condition: asset?.condition ?? 'GOOD',
    expiry: asset?.expiry_date ?? '',
    expiryType: asset?.expiry_type ?? '',
    description: asset?.description ?? '',
    status: asset?.status ?? 'ACTIVE',
    note: '',
  }
}

/** BR-AST-01/02: register an asset, or (with `asset`) change any of its details. */
export function AssetFormDialog({ asset, onClose }: { asset: Asset | null; onClose: () => void }) {
  const { t } = useTranslation()
  const errorMessage = useErrorMessage()
  const navigate = useNavigate()
  const departmentName = useDepartmentName()
  const categories = useCategories()
  const departments = useActiveDepartments()
  const create = useCreateAsset()
  const update = useUpdateAsset(asset?.id ?? 0)
  const save = asset ? update : create
  const [form, setForm] = useState<Form>(() => initial(asset))
  const [custodian, setCustodian] = useState<ChosenMember | null>(
    asset?.custodian ? { id: asset.custodian.id, name: asset.custodian.name, member_no: '' } : null,
  )
  const [missing, setMissing] = useState<Set<string>>(new Set())
  const need = (field: string) => (missing.has(field) ? t('validation.required') : undefined)
  const set = (field: keyof Form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [field]: e.target.value })
  const methods = useEnumOptions('acquisitionMethod', ACQUISITION_METHODS)
  const conditions = useEnumOptions('condition', CONDITIONS)
  const expiryTypes = useEnumOptions('expiryType', EXPIRY_TYPES)
  const statuses = useEnumOptions('assetStatus', HAND_STATUSES)
  const pending = asset?.status === 'PENDING_DISPOSAL'

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const gaps = new Set<string>()
    if (!form.name.trim()) gaps.add('name')
    if (!asset && !form.category) gaps.add('category')
    if (form.expiry && !form.expiryType) gaps.add('expiryType')
    if (!form.expiry && form.expiryType) gaps.add('expiry')
    if (!(Number(form.quantity) >= 1)) gaps.add('quantity')
    setMissing(gaps)
    if (gaps.size > 0) return
    const fields = {
      name: form.name.trim(),
      acquisition_method: form.method as (typeof ACQUISITION_METHODS)[number],
      acquisition_date: form.acquired || null,
      supplier_or_donor: form.source.trim() || null,
      cost: form.cost.trim() || null,
      quantity: Number(form.quantity),
      department_id: form.department ? Number(form.department) : null,
      location: form.location.trim() || null,
      serial_no: form.serial.trim() || null,
      custodian_member_id: custodian?.id ?? null,
      condition: form.condition as (typeof CONDITIONS)[number],
      expiry_date: form.expiry || null,
      expiry_type: (form.expiryType || null) as (typeof EXPIRY_TYPES)[number] | null,
      description: form.description.trim() || null,
    }
    try {
      if (asset) {
        await update.mutateAsync({
          ...fields,
          ...(pending ? {} : { status: form.status as (typeof HAND_STATUSES)[number] }),
          note: form.note.trim() || null,
        })
        onClose()
      } else {
        const made = await create.mutateAsync({ ...fields, category_id: Number(form.category) })
        onClose()
        void navigate(`/assets/${made.id}`)
      }
    } catch {
      // shown below
    }
  }

  return (
    <Dialog title={asset ? t('assets.edit') : t('assets.new')} onClose={onClose}>
      <form noValidate onSubmit={(e) => void submit(e)} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField
            label={t('assets.name')}
            maxLength={150}
            value={form.name}
            error={need('name')}
            onChange={set('name')}
          />
          {asset ? (
            <TextField label={t('assets.category')} value={asset.category.name} disabled />
          ) : (
            <Select
              label={t('assets.category')}
              placeholder={t('common.choose')}
              value={form.category}
              error={need('category')}
              onChange={set('category')}
              options={(categories.data ?? [])
                .filter((c) => c.is_active)
                .map((c) => ({ value: String(c.id), label: c.name }))}
            />
          )}
          <Select
            label={t('assets.acquisitionMethod')}
            value={form.method}
            onChange={set('method')}
            options={methods}
          />
          <TextField
            label={t('assets.acquisitionDate')}
            type="date"
            max={todayIso()}
            value={form.acquired}
            onChange={set('acquired')}
          />
          <TextField
            label={t('assets.supplierOrDonor')}
            maxLength={150}
            value={form.source}
            onChange={set('source')}
          />
          <TextField
            label={t('assets.cost')}
            inputMode="decimal"
            value={form.cost}
            onChange={set('cost')}
          />
          <TextField
            label={t('assets.quantity')}
            type="number"
            min={1}
            value={form.quantity}
            error={need('quantity')}
            onChange={set('quantity')}
          />
          <TextField
            label={t('assets.serialNo')}
            maxLength={100}
            value={form.serial}
            onChange={set('serial')}
          />
          <Select
            label={t('assets.department')}
            placeholder={t('assets.noDepartment')}
            value={form.department}
            onChange={set('department')}
            options={(departments.data ?? []).map((d) => ({
              value: String(d.id),
              label: departmentName(d),
            }))}
          />
          <TextField
            label={t('assets.location')}
            maxLength={150}
            value={form.location}
            onChange={set('location')}
          />
          <Select
            label={t('assets.condition')}
            value={form.condition}
            onChange={set('condition')}
            options={conditions}
          />
          {asset && !pending && (
            <Select
              label={t('assets.status')}
              value={form.status}
              onChange={set('status')}
              options={statuses}
            />
          )}
          <TextField
            label={t('assets.expiryDate')}
            type="date"
            value={form.expiry}
            error={need('expiry')}
            hint={t('assets.expiryHint')}
            onChange={set('expiry')}
          />
          <Select
            label={t('assets.expiryType')}
            placeholder={t('assets.noExpiry')}
            value={form.expiryType}
            error={need('expiryType')}
            onChange={set('expiryType')}
            options={expiryTypes}
          />
        </div>
        <MemberPicker
          label={t('assets.custodian')}
          value={custodian}
          statuses={['ACTIVE', 'NON_MEMBER']}
          hint={t('assets.custodianHint')}
          onChange={setCustodian}
        />
        <TextArea
          label={t('assets.description')}
          maxLength={2000}
          value={form.description}
          onChange={set('description')}
        />
        {asset && (
          <TextField
            label={t('assets.note')}
            maxLength={500}
            hint={t('assets.noteHint')}
            value={form.note}
            onChange={set('note')}
          />
        )}
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? t('common.wait') : asset ? t('common.save') : t('assets.register')}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
