import type { ResumeDocument } from '../../api/resumeTypes'
import { Field } from '../ui/Field'
import { Input } from '../ui/Input'
import { Textarea } from '../ui/Textarea'

interface Props {
  resume: ResumeDocument
  onChange: (resume: ResumeDocument) => void
}

const lines = (value: string) => value.split('\n').map((line) => line.trim()).filter(Boolean)

export function ResumeEditor({ resume, onChange }: Props) {
  const set = (patch: Partial<ResumeDocument>) => onChange({ ...resume, ...patch })

  return (
    <div className="flex flex-col gap-4">
      <Field label="Título">
        <Input value={resume.headline} onChange={(e) => set({ headline: e.target.value })} />
      </Field>
      <Field label="Resumo">
        <Textarea rows={5} value={resume.summary} onChange={(e) => set({ summary: e.target.value })} />
      </Field>
      {resume.experiences.map((item, index) => (
        <Field key={index} label={`${item.title} · ${item.company}`} hint="Um tópico por linha.">
          <Textarea
            rows={Math.max(3, item.bullets.length + 1)}
            defaultValue={item.bullets.join('\n')}
            onBlur={(e) =>
              set({
                experiences: resume.experiences.map((other, otherIndex) =>
                  otherIndex === index ? { ...other, bullets: lines(e.target.value) } : other,
                ),
              })
            }
          />
        </Field>
      ))}
      <Field label="Competências" hint="Separadas por vírgula, as mais pedidas pela vaga primeiro.">
        <Textarea
          rows={3}
          defaultValue={resume.skills.join(', ')}
          onBlur={(e) => set({ skills: e.target.value.split(',').map((skill) => skill.trim()).filter(Boolean) })}
        />
      </Field>
    </div>
  )
}
