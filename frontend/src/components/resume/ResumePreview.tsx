import type { ReactNode } from 'react'
import type { ResumeDocument } from '../../api/resumeTypes'
import { PLACEHOLDER } from '../../api/resumeTypes'

function Marked({ text }: { text: string }) {
  const parts = text.split(/(\[PREENCHER[^\]]*\])/g)
  return (
    <>
      {parts.map((part, index) =>
        part.startsWith(PLACEHOLDER) ? (
          <mark key={index} className="rounded bg-amber-200 px-0.5 text-black">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-4">
      <h2 className="mb-1.5 border-b border-black pb-0.5 text-[11px] font-bold uppercase tracking-[0.04em]">{title}</h2>
      {children}
    </section>
  )
}

export function ResumePreview({ resume }: { resume: ResumeDocument }) {
  return (
    <div className="mx-auto w-full max-w-[720px] rounded-[6px] bg-white px-10 py-9 font-[Arial,Helvetica,sans-serif] text-[12.5px] leading-[1.4] text-[#111] shadow-[0_10px_30px_rgba(0,0,0,.25)]">
      <h1 className="text-[24px] font-bold leading-tight">{resume.fullName || 'Seu nome'}</h1>
      {resume.headline && (
        <p className="mt-0.5 text-[13.5px] font-bold">
          <Marked text={resume.headline} />
        </p>
      )}
      {resume.contacts.length > 0 && <p className="mt-0.5 text-[#333]">{resume.contacts.join(' | ')}</p>}
      {resume.summary && (
        <Section title="Resumo">
          {resume.summary.split('\n').map((paragraph, index) => (
            <p key={index} className="mb-1">
              <Marked text={paragraph} />
            </p>
          ))}
        </Section>
      )}
      {resume.experiences.length > 0 && (
        <Section title="Experiência profissional">
          {resume.experiences.map((item, index) => (
            <div key={index} className="mb-2.5">
              <h3 className="font-bold">{item.title}</h3>
              <p className="text-[#333]">{[item.company, item.location, item.period].filter(Boolean).join(' | ')}</p>
              {item.bullets.length > 0 && (
                <ul className="mt-0.5 list-disc pl-5">
                  {item.bullets.map((bullet, bulletIndex) => (
                    <li key={bulletIndex}>
                      <Marked text={bullet} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </Section>
      )}
      {resume.education.length > 0 && (
        <Section title="Formação acadêmica">
          {resume.education.map((item, index) => (
            <div key={index} className="mb-1.5">
              <h3 className="font-bold">{item.degree || item.school}</h3>
              <p className="text-[#333]">{[item.degree ? item.school : '', item.period].filter(Boolean).join(' | ')}</p>
            </div>
          ))}
        </Section>
      )}
      {resume.skills.length > 0 && (
        <Section title="Competências">
          <p>{resume.skills.join(', ')}</p>
        </Section>
      )}
      {resume.certifications.length > 0 && (
        <Section title="Certificações">
          <ul className="list-disc pl-5">
            {resume.certifications.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </Section>
      )}
      {resume.languages.length > 0 && (
        <Section title="Idiomas">
          <p>{resume.languages.join(', ')}</p>
        </Section>
      )}
    </div>
  )
}

export function countPlaceholders(resume: ResumeDocument): number {
  const text = [resume.headline, resume.summary, ...resume.experiences.flatMap((item) => item.bullets)].join('\n')
  return (text.match(/\[PREENCHER/g) ?? []).length
}
