import { useTranslation } from 'react-i18next'

import { Select } from '../../components/ui/Select'
import {
  NEEDS_DEPARTMENT,
  SCOPED_ROLES,
  useDepartmentNames,
  useRoles,
  type Role,
  type RoleGrant,
} from './api'

const isScoped = (code: string) => (SCOPED_ROLES as readonly string[]).includes(code)
const needsDepartment = (code: string) => (NEEDS_DEPARTMENT as readonly string[]).includes(code)

/** The roles of one account. A role is ticked; a department leader names the departments
 * they lead, and an elder serves the whole church, some departments, or both. */
export function RolesEditor({
  value,
  onChange,
}: {
  value: RoleGrant[]
  onChange: (next: RoleGrant[]) => void
}) {
  const { t } = useTranslation()
  const roles = useRoles()
  if (!roles.data) return <p className="text-sm text-slate-600">{t('common.loading')}</p>

  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm font-medium text-slate-700">{t('users.roles')}</legend>
      {roles.data.map((role) =>
        isScoped(role.code) ? (
          <ScopedRole key={role.code} role={role} value={value} onChange={onChange} />
        ) : (
          <label key={role.code} className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-1"
              checked={value.some((g) => g.role_code === role.code)}
              onChange={(e) =>
                onChange(
                  e.target.checked
                    ? [...value, { role_code: role.code, department_id: null }]
                    : value.filter((g) => g.role_code !== role.code),
                )
              }
            />
            <RoleText role={role} />
          </label>
        ),
      )}
    </fieldset>
  )
}

function RoleText({ role }: { role: Role }) {
  return (
    <span>
      {role.name}
      {role.description && <span className="block text-xs text-slate-500">{role.description}</span>}
    </span>
  )
}

function ScopedRole({
  role,
  value,
  onChange,
}: {
  role: Role
  value: RoleGrant[]
  onChange: (next: RoleGrant[]) => void
}) {
  const { t, i18n } = useTranslation()
  const departments = useDepartmentNames()
  const english = i18n.resolvedLanguage === 'en'
  const name = (id: number) => {
    const d = departments.data?.find((x) => x.id === id)
    return d ? (english ? d.name_en : d.name_sw) : `#${id}`
  }
  const mine = value.filter((g) => g.role_code === role.code)
  const chosen = mine.flatMap((g) => (g.department_id ? [g.department_id] : []))
  const wholeChurch = mine.some((g) => g.department_id === null || g.department_id === undefined)
  const others = value.filter((g) => g.role_code !== role.code)
  const set = (whole: boolean, ids: number[]) =>
    onChange([
      ...others,
      ...(whole ? [{ role_code: role.code, department_id: null }] : []),
      ...ids.map((id) => ({ role_code: role.code, department_id: id })),
    ])
  const options = (departments.data ?? [])
    .filter((d) => d.is_active && !chosen.includes(d.id))
    .map((d) => ({ value: String(d.id), label: english ? d.name_en : d.name_sw }))

  return (
    <div className="rounded-md border border-slate-200 p-2 text-sm">
      <RoleText role={role} />
      {!needsDepartment(role.code) && (
        <label className="mt-2 flex items-center gap-2">
          <input
            type="checkbox"
            checked={wholeChurch}
            onChange={(e) => set(e.target.checked, chosen)}
          />
          {t('users.wholeChurch')}
        </label>
      )}
      {chosen.length > 0 && (
        <ul
          aria-label={t('users.departmentsOf', { role: role.name })}
          className="mt-2 flex flex-wrap gap-2"
        >
          {chosen.map((id) => (
            <li key={id} className="flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5">
              {name(id)}
              <button
                type="button"
                className="text-slate-500 hover:text-red-700"
                aria-label={t('users.removeDepartment', { name: name(id) })}
                onClick={() =>
                  set(
                    wholeChurch,
                    chosen.filter((x) => x !== id),
                  )
                }
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-2 w-64">
        <Select
          label={t('users.addDepartment', { role: role.name })}
          placeholder={t('users.chooseDepartment')}
          value=""
          options={options}
          onChange={(e) => e.target.value && set(wholeChurch, [...chosen, Number(e.target.value)])}
        />
      </div>
    </div>
  )
}
