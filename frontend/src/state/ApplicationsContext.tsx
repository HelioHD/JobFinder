import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { applicationApi } from '../api/client'
import type { Application, ApplicationCreate, ApplicationUpdate } from '../api/applicationTypes'

interface ApplicationsState {
  applications: Application[]
  byJob: Map<string, Application>
  loaded: boolean
  reload: () => Promise<void>
  track: (payload: ApplicationCreate) => Promise<Application>
  update: (id: string, change: ApplicationUpdate) => Promise<Application>
  remove: (id: string) => Promise<void>
}

const ApplicationsContext = createContext<ApplicationsState | null>(null)

export function ApplicationsProvider({ children }: { children: ReactNode }) {
  const [applications, setApplications] = useState<Application[]>([])
  const [loaded, setLoaded] = useState(false)

  const reload = useCallback(async () => {
    setApplications(await applicationApi.list())
    setLoaded(true)
  }, [])

  useEffect(() => {
    reload().catch(() => setLoaded(true))
  }, [reload])

  const replace = (next: Application) =>
    setApplications((current) => [next, ...current.filter((item) => item.id !== next.id)])

  const value = useMemo<ApplicationsState>(
    () => ({
      applications,
      byJob: new Map(applications.filter((item) => item.jobId).map((item) => [item.jobId as string, item])),
      loaded,
      reload,
      track: async (payload) => {
        let created = await applicationApi.create(payload)
        const statusChanged = payload.status && created.status !== payload.status
        const reviewChanged = payload.reviewId && created.reviewId !== payload.reviewId
        if (statusChanged || reviewChanged) {
          created = await applicationApi.update(created.id, { status: payload.status, reviewId: payload.reviewId })
        }
        replace(created)
        return created
      },
      update: async (id, change) => {
        const updated = await applicationApi.update(id, change)
        replace(updated)
        return updated
      },
      remove: async (id) => {
        await applicationApi.remove(id)
        setApplications((current) => current.filter((item) => item.id !== id))
      },
    }),
    [applications, loaded, reload],
  )

  return <ApplicationsContext.Provider value={value}>{children}</ApplicationsContext.Provider>
}

export function useApplications(): ApplicationsState {
  const state = useContext(ApplicationsContext)
  if (!state) throw new Error('useApplications must be used inside ApplicationsProvider')
  return state
}
