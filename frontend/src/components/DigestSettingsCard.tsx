import { useEffect, useState } from 'react'
import { CalendarClock, Send } from 'lucide-react'
import { dashboardApi, ApiError } from '../api/client'
import type { DigestSettings, DigestSettingsUpdate } from '../api/dashboardTypes'
import { Card, CardBody, CardHeader } from './ui/Card'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Field } from './ui/Field'
import { Input } from './ui/Input'
import { Select } from './ui/Select'

const HOURS = Array.from({ length: 24 }, (_, hour) => hour)

function Toggle({
  checked,
  onChange,
  label,
  detail,
}: {
  checked: boolean
  onChange: (value: boolean) => void
  label: string
  detail: string
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-md p-2 hover:bg-raised">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-0.5 h-4 w-4 rounded border-line bg-raised text-accent focus:ring-focus"
      />
      <span>
        <span className="block text-sm text-ink">{label}</span>
        <span className="mt-0.5 block text-xs text-muted">{detail}</span>
      </span>
    </label>
  )
}

export function DigestSettingsCard({
  emailConfigured,
  onChanged,
}: {
  emailConfigured: boolean
  onChanged: () => void
}) {
  const [settings, setSettings] = useState<DigestSettings | null>(null)
  const [recipient, setRecipient] = useState('')
  const [saving, setSaving] = useState(false)
  const [sending, setSending] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    dashboardApi
      .digest()
      .then((loaded) => {
        setSettings(loaded)
        setRecipient(loaded.recipient)
      })
      .catch((e) => setMessage({ ok: false, text: (e as Error).message }))
  }, [])

  const save = async (change: DigestSettingsUpdate) => {
    setSaving(true)
    try {
      const updated = await dashboardApi.updateDigest(change)
      setSettings(updated)
      setRecipient(updated.recipient)
      onChanged()
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : (e as Error).message })
    } finally {
      setSaving(false)
    }
  }

  const sendNow = async () => {
    setSending(true)
    setMessage(null)
    try {
      const result = await dashboardApi.sendDigestNow()
      setMessage({ ok: result.sent, text: result.message })
      setSettings(await dashboardApi.digest())
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : (e as Error).message })
    } finally {
      setSending(false)
    }
  }

  return (
    <Card>
      <CardHeader className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-ink">
            <CalendarClock className="mr-2 inline h-4 w-4 text-ink-soft" />
            Resumo diário
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            O painel "Hoje" no seu e-mail, uma vez por dia: vagas novas que combinam, o que pede ação e o que falta
            configurar.
          </p>
        </div>
        {settings?.enabled ? <Badge variant="success">ligado</Badge> : <Badge>desligado</Badge>}
      </CardHeader>
      <CardBody className="space-y-4">
        {settings && (
          <>
            <Toggle
              checked={settings.enabled}
              onChange={(enabled) => save({ enabled })}
              label="Mandar o resumo todo dia"
              detail={emailConfigured ? 'Usa o Gmail configurado acima.' : 'Precisa do Gmail configurado acima.'}
            />
            <div className="grid gap-3 sm:grid-cols-[10rem_1fr_auto] sm:items-end">
              <Field label="Horário">
                <Select value={settings.hour} onChange={(event) => save({ hour: Number(event.target.value) })}>
                  {HOURS.map((hour) => (
                    <option key={hour} value={hour}>
                      {String(hour).padStart(2, '0')}:00
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Destinatário (em branco usa o e-mail do perfil)">
                <Input
                  type="email"
                  value={recipient}
                  onChange={(event) => setRecipient(event.target.value)}
                  onBlur={() => recipient !== settings.recipient && save({ recipient })}
                  placeholder="voce@email.com"
                />
              </Field>
              <Button
                variant="secondary"
                onClick={sendNow}
                loading={sending}
                disabled={!emailConfigured || saving}
                leftIcon={<Send className="h-4 w-4" />}
              >
                Enviar agora
              </Button>
            </div>
            <Toggle
              checked={settings.searchBefore}
              onChange={(searchBefore) => save({ searchBefore })}
              label="Buscar vagas antes de montar o resumo"
              detail="Roda uma busca com os cargos, região e modalidade das suas preferências (vagas dos últimos 7 dias)."
            />
            <Toggle
              checked={settings.skipWhenEmpty}
              onChange={(skipWhenEmpty) => save({ skipWhenEmpty })}
              label="Não mandar quando não tiver nada"
              detail="Sem vaga nova e sem ação pendente, o e-mail do dia não sai. O botão Enviar agora manda sempre."
            />
            <p className="text-xs text-muted">
              Último envio: {settings.lastSentAt ? new Date(settings.lastSentAt).toLocaleString('pt-BR') : 'nunca'}
              {settings.lastResult && ` · ${settings.lastResult}`}
            </p>
          </>
        )}
        {message && (
          <div
            className={`rounded-md border p-3 text-xs ${
              message.ok ? 'border-success/30 bg-success/10 text-success' : 'border-warning/30 bg-warning/10 text-warning'
            }`}
          >
            {message.text}
          </div>
        )}
      </CardBody>
    </Card>
  )
}
