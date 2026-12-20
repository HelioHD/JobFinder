import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { SearchPage } from './pages/SearchPage'
import { TodayPage } from './pages/TodayPage'
import { JobsPage } from './pages/JobsPage'
import { FiltersPage } from './pages/FiltersPage'
import { SettingsPage } from './pages/SettingsPage'
import { LearnFinderPage } from './pages/LearnFinderPage'
import { ProfilePage } from './pages/ProfilePage'
import { LinkedInPage } from './pages/LinkedInPage'
import { ResumePage } from './pages/ResumePage'
import { ReviewPage } from './pages/ReviewPage'
import { MatchesPage } from './pages/MatchesPage'
import { ApplicationsPage } from './pages/ApplicationsPage'
import { OutboxPage } from './pages/OutboxPage'
import { SourcesPage } from './pages/SourcesPage'
import { ApplicationsProvider } from './state/ApplicationsContext'

function App() {
  return (
    <ApplicationsProvider>
      <Layout>
        <Routes>
          <Route path="/" element={<TodayPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/matches" element={<MatchesPage />} />
          <Route path="/applications" element={<ApplicationsPage />} />
          <Route path="/outbox" element={<OutboxPage />} />
          <Route path="/jobs" element={<JobsPage />} />
          <Route path="/saved" element={<FiltersPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/linkedin" element={<LinkedInPage />} />
          <Route path="/resume" element={<ResumePage />} />
          <Route path="/resume/review/:reviewId" element={<ReviewPage />} />
          <Route path="/learn" element={<LearnFinderPage />} />
          <Route path="/sources" element={<SourcesPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </Layout>
    </ApplicationsProvider>
  )
}

export default App
