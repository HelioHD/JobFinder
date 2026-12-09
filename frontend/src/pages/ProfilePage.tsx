import { useEffect, useState, type ReactNode } from 'react'
import { Save } from 'lucide-react'
import { ApiError, profileApi } from '../api/client'
import {
  EMPTY_CERTIFICATION,
  EMPTY_EDUCATION,
  EMPTY_EXPERIENCE,
  EMPTY_LANGUAGE,
  IMPORT_KIND_LABELS,
  mergeDraft,
  type CandidateProfile,
  type JobPreferences,
  type MergeMode,
  type ProfileImportResult,
} from '../api/profileTypes'
import {
  JOB_TYPE_LABELS,
  LOCATION_MODE_LABELS,
  SENIORITY_LABELS,
  type JobType,
  type LocationMode,
  type Seniority,
} from '../api/types'
import { ImportPanel } from '../components/profile/ImportPanel'
import { RepeatableList } from '../components/profile/RepeatableList'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { CheckboxGroup } from '../components/ui/CheckboxGroup'
import { Field } from '../components/ui/Field'
import { Input } from '../components/ui/Input'
import { TagInput } from '../components/ui/TagInput'
import { Textarea } from '../components/ui/Textarea'

function optionsFrom<T extends string>(labels: Record<T, string>, skip: T[] = []) {
  return (Object.keys(labels) as T[])
    .filter((value) => !skip.includes(value))
    .map((value) => ({ value, label: labels[value] }))
}

const JOB_TYPE_OPTIONS = optionsFrom<JobType>(JOB_TYPE_LABELS, ['unknown'])
const SENIORITY_OPTIONS = optionsFrom<Seniority>(SENIORITY_LABELS, ['unknown'])
const LOCATION_OPTIONS = optionsFrom<LocationMode>(LOCATION_MODE_LABELS, ['any'])

function Section({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <h2 className="text-base font-semibold text-ink">{title}</h2>
        {hint && <p className="mt-0.5 text-sm text-ink-soft">{hint}</p>}
      </CardHeader>
      <CardBody className="flex flex-col gap-4">{children}</CardBody>
    </Card>
  )
}

export function ProfilePage() {
  const [profile, setProfile] = useState<CandidateProfile | null>(null)
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)

  useEffect(() => {
    profileApi
      .get()
      .then(setProfile)
      .catch((err) => setMessage({ kind: 'error', text: err instanceof ApiError ? err.message : String(err) }))
  }, [])

  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  if (!profile) {
    return <p className="text-sm text-muted">{message?.text ?? 'Carregando perfil…'}</p>
  }

  const set = <K extends keyof CandidateProfile>(key: K, value: CandidateProfile[K]) => {
    setProfile({ ...profile, [key]: value })
    setDirty(true)
    setMessage(null)
  }
  const setPref = <K extends keyof JobPreferences>(key: K, value: JobPreferences[K]) =>
    set('preferences', { ...profile.preferences, [key]: value })

  const applyImport = async (result: ProfileImportResult, mode: MergeMode) => {
    // The PDF import stores cvText and the import log server-side, so reload before merging.
    const fresh = await profileApi.get()
    setProfile(mergeDraft({ ...fresh, preferences: profile.preferences }, result.draft, mode))
    setDirty(true)
    setMessage({ kind: 'ok', text: 'Dados importados. Revise e clique em Salvar perfil.' })
  }

  const save = async () => {
    setSaving(true)
    try {
      setProfile(await profileApi.save(profile))
      setDirty(false)
      setMessage({ kind: 'ok', text: 'Perfil salvo.' })
    } catch (err) {
      setMessage({ kind: 'error', text: err instanceof ApiError ? err.message : String(err) })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-6 pb-24">
      <header>
        <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">05 · Candidato</p>
        <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">Meu perfil</h1>
        <p className="mt-1 max-w-[65ch] text-sm text-ink-soft">
          A base que a IA vai usar pra pontuar vagas, sugerir texto pro LinkedIn e preparar candidaturas.
        </p>
      </header>

      <ImportPanel onApply={applyImport} />

      <Section title="Dados pessoais">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Nome completo">
            <Input value={profile.fullName} onChange={(e) => set('fullName', e.target.value)} />
          </Field>
          <Field label="Título profissional" hint="Ex.: Desenvolvedor Backend Node.js">
            <Input value={profile.headline} onChange={(e) => set('headline', e.target.value)} />
          </Field>
          <Field label="E-mail">
            <Input type="email" value={profile.email} onChange={(e) => set('email', e.target.value)} />
          </Field>
          <Field label="Telefone">
            <Input value={profile.phone} onChange={(e) => set('phone', e.target.value)} />
          </Field>
          <Field label="Cidade">
            <Input value={profile.location} onChange={(e) => set('location', e.target.value)} />
          </Field>
          <Field label="LinkedIn">
            <Input value={profile.linkedinUrl} onChange={(e) => set('linkedinUrl', e.target.value)} />
          </Field>
          <Field label="Portfólio / GitHub" className="sm:col-span-2">
            <Input value={profile.portfolioUrl} onChange={(e) => set('portfolioUrl', e.target.value)} />
          </Field>
        </div>
        <Field label="Resumo">
          <Textarea rows={5} value={profile.summary} onChange={(e) => set('summary', e.target.value)} />
        </Field>
      </Section>

      <Section title="Competências" hint="Enter ou vírgula pra adicionar.">
        <TagInput value={profile.skills} onChange={(v) => set('skills', v)} placeholder="Ex.: Python, Atendimento" />
      </Section>

      <Section title="Experiência">
        <RepeatableList
          items={profile.experiences}
          onChange={(v) => set('experiences', v)}
          emptyItem={EMPTY_EXPERIENCE}
          addLabel="Adicionar experiência"
          emptyText="Nenhuma experiência cadastrada."
          renderItem={(item, update) => (
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Cargo">
                <Input value={item.title} onChange={(e) => update({ title: e.target.value })} />
              </Field>
              <Field label="Empresa">
                <Input value={item.company} onChange={(e) => update({ company: e.target.value })} />
              </Field>
              <Field label="Início">
                <Input value={item.startDate} onChange={(e) => update({ startDate: e.target.value })} />
              </Field>
              <Field label="Fim" hint="Vazio = atual">
                <Input value={item.endDate} onChange={(e) => update({ endDate: e.target.value })} />
              </Field>
              <Field label="Local" className="sm:col-span-2">
                <Input value={item.location} onChange={(e) => update({ location: e.target.value })} />
              </Field>
              <Field label="O que fazia" className="sm:col-span-2">
                <Textarea
                  rows={3}
                  value={item.description}
                  onChange={(e) => update({ description: e.target.value })}
                />
              </Field>
            </div>
          )}
        />
      </Section>

      <Section title="Formação">
        <RepeatableList
          items={profile.education}
          onChange={(v) => set('education', v)}
          emptyItem={EMPTY_EDUCATION}
          addLabel="Adicionar formação"
          emptyText="Nenhuma formação cadastrada."
          renderItem={(item, update) => (
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Instituição">
                <Input value={item.school} onChange={(e) => update({ school: e.target.value })} />
              </Field>
              <Field label="Curso / grau">
                <Input value={item.degree} onChange={(e) => update({ degree: e.target.value })} />
              </Field>
              <Field label="Área">
                <Input value={item.field} onChange={(e) => update({ field: e.target.value })} />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Início">
                  <Input value={item.startDate} onChange={(e) => update({ startDate: e.target.value })} />
                </Field>
                <Field label="Fim">
                  <Input value={item.endDate} onChange={(e) => update({ endDate: e.target.value })} />
                </Field>
              </div>
            </div>
          )}
        />
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Certificações">
          <RepeatableList
            items={profile.certifications}
            onChange={(v) => set('certifications', v)}
            emptyItem={EMPTY_CERTIFICATION}
            addLabel="Adicionar certificação"
            emptyText="Nenhuma certificação."
            renderItem={(item, update) => (
              <div className="grid gap-3">
                <Field label="Nome">
                  <Input value={item.name} onChange={(e) => update({ name: e.target.value })} />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Emissor">
                    <Input value={item.issuer} onChange={(e) => update({ issuer: e.target.value })} />
                  </Field>
                  <Field label="Data">
                    <Input value={item.date} onChange={(e) => update({ date: e.target.value })} />
                  </Field>
                </div>
              </div>
            )}
          />
        </Section>

        <Section title="Idiomas">
          <RepeatableList
            items={profile.languages}
            onChange={(v) => set('languages', v)}
            emptyItem={EMPTY_LANGUAGE}
            addLabel="Adicionar idioma"
            emptyText="Nenhum idioma."
            renderItem={(item, update) => (
              <div className="grid grid-cols-2 gap-3">
                <Field label="Idioma">
                  <Input value={item.name} onChange={(e) => update({ name: e.target.value })} />
                </Field>
                <Field label="Nível">
                  <Input value={item.level} onChange={(e) => update({ level: e.target.value })} />
                </Field>
              </div>
            )}
          />
        </Section>
      </div>

      <Section title="Que vaga você procura" hint="Usado na pontuação das vagas (etapa 11).">
        <Field label="Cargos desejados">
          <TagInput
            value={profile.preferences.desiredRoles}
            onChange={(v) => setPref('desiredRoles', v)}
            placeholder="Ex.: Desenvolvedor Backend, Atendente"
          />
        </Field>
        <Field label="Senioridade">
          <CheckboxGroup
            options={SENIORITY_OPTIONS}
            selected={profile.preferences.seniorities}
            onChange={(v) => setPref('seniorities', v)}
            columns={3}
          />
        </Field>
        <Field label="Tipo de contrato">
          <CheckboxGroup
            options={JOB_TYPE_OPTIONS}
            selected={profile.preferences.jobTypes}
            onChange={(v) => setPref('jobTypes', v)}
            columns={3}
          />
        </Field>
        <Field label="Modalidade">
          <CheckboxGroup
            options={LOCATION_OPTIONS}
            selected={profile.preferences.locationModes}
            onChange={(v) => setPref('locationModes', v)}
            columns={2}
          />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Região" hint="Pra presencial e híbrido. Ex.: Brasília - DF">
            <Input value={profile.preferences.region} onChange={(e) => setPref('region', e.target.value)} />
          </Field>
          <Field label="Salário mínimo (R$)">
            <Input
              type="number"
              min={0}
              value={profile.preferences.minSalary ?? ''}
              onChange={(e) => setPref('minSalary', e.target.value === '' ? null : Number(e.target.value))}
            />
          </Field>
        </div>
        <Field label="Não aceito" hint="Termos que derrubam a vaga. Ex.: escala 6x1, PJ, viagens">
          <TagInput value={profile.preferences.dealBreakers} onChange={(v) => setPref('dealBreakers', v)} />
        </Field>
      </Section>

      {profile.imports.length > 0 && (
        <Section title="Importações">
          <ul className="flex flex-col gap-1 font-mono text-xs text-ink-soft">
            {[...profile.imports].reverse().map((record) => (
              <li key={record.importedAt}>
                {new Date(record.importedAt).toLocaleString('pt-BR')} · {IMPORT_KIND_LABELS[record.kind]} ·{' '}
                {record.fileName}
              </li>
            ))}
          </ul>
        </Section>
      )}

      <div className="sticky bottom-0 -mx-6 flex items-center justify-end gap-4 border-t border-line bg-bg/95 px-6 py-3 backdrop-blur">
        {message && (
          <p className={message.kind === 'ok' ? 'text-sm text-success' : 'text-sm text-danger'}>{message.text}</p>
        )}
        {dirty && !message && <p className="text-sm text-warning">Alterações não salvas</p>}
        <Button leftIcon={<Save className="h-4 w-4" />} loading={saving} disabled={!dirty} onClick={save}>
          Salvar perfil
        </Button>
      </div>
    </div>
  )
}
