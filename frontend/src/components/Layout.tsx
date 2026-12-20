import { useState, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { Search, Briefcase, Bookmark, Settings, GraduationCap, UserRound, Moon, Sun, Sparkles, ScanSearch, FileText, ClipboardList, Send, Activity, LayoutDashboard } from 'lucide-react'
import { cn } from '../lib/cn'

const NAV = [
  { to: '/', label: 'Hoje', icon: LayoutDashboard, end: true },
  { to: '/search', label: 'Buscar', icon: Search, end: false },
  { to: '/matches', label: 'Para você', icon: Sparkles, end: false },
  { to: '/applications', label: 'Candidaturas', icon: ClipboardList, end: false },
  { to: '/outbox', label: 'Envios', icon: Send, end: false },
  { to: '/jobs', label: 'Vagas coletadas', icon: Briefcase, end: false },
  { to: '/saved', label: 'Filtros salvos', icon: Bookmark, end: false },
  { to: '/profile', label: 'Meu perfil', icon: UserRound, end: false },
  { to: '/linkedin', label: 'Análise LinkedIn', icon: ScanSearch, end: false },
  { to: '/resume', label: 'Currículo', icon: FileText, end: false },
  { to: '/learn', label: 'LearnFinder', icon: GraduationCap, end: false },
  { to: '/sources', label: 'Saúde das fontes', icon: Activity, end: false },
  { to: '/settings', label: 'Configurações', icon: Settings, end: false },
]

type Theme = 'dark' | 'light'

function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(
    () => (document.documentElement.dataset.theme as Theme) || 'dark',
  )
  const toggle = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    localStorage.setItem('jobfinder.theme', next)
    setTheme(next)
  }
  return [theme, toggle]
}

export function Layout({ children }: { children: ReactNode }) {
  const [theme, toggleTheme] = useTheme()

  return (
    <div className="flex h-full min-h-screen bg-bg">
      <aside className="sticky top-0 flex h-screen w-60 flex-shrink-0 flex-col border-r border-line bg-bg px-3 py-6">
        <div className="mb-8 px-3">
          <p className="text-[22px] font-semibold leading-none tracking-[-0.04em] text-ink">
            JobFinder<span className="text-accent">_</span>
          </p>
          <p className="mt-2 font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
            v0.17 · 9 fontes
          </p>
        </div>

        <nav className="flex flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-full px-3 py-2 text-sm font-medium transition-colors',
                  isActive ? 'bg-brand-soft text-accent' : 'text-ink-soft hover:bg-surface hover:text-ink',
                )
              }
            >
              <Icon className="h-4 w-4" strokeWidth={1.6} />
              <span className="flex-1">{label}</span>
            </NavLink>
          ))}
        </nav>

        <button
          type="button"
          onClick={toggleTheme}
          className="mt-auto flex items-center gap-3 rounded-full border border-line px-3 py-2 font-mono text-[11.5px] uppercase tracking-[0.08em] text-ink-soft transition-colors hover:text-ink"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" strokeWidth={1.6} /> : <Moon className="h-4 w-4" strokeWidth={1.6} />}
          {theme === 'dark' ? 'Tema claro' : 'Tema escuro'}
        </button>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-5xl px-6 py-8">{children}</div>
      </main>
    </div>
  )
}
