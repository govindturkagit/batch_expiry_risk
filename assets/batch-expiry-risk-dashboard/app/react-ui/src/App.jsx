import { BrowserRouter, Routes, Route, NavLink, useNavigate } from 'react-router-dom'
import {
  ShellBar,
  ShellBarItem,
  NavigationLayout,
  SideNavigation,
  SideNavigationItem,
} from '@ui5/webcomponents-react'
import '@ui5/webcomponents-icons/dist/home.js'
import '@ui5/webcomponents-icons/dist/alert.js'
import '@ui5/webcomponents-icons/dist/history.js'
import DashboardHome from './pages/DashboardHome.jsx'
import BatchDetail from './pages/BatchDetail.jsx'
import ExceptionsPage from './pages/ExceptionsPage.jsx'
import RunHistoryPage from './pages/RunHistoryPage.jsx'

function AppShell() {
  const navigate = useNavigate()

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh' }}>
      <ShellBar
        primaryTitle="Batch Expiry Risk"
        secondaryTitle="Management Dashboard"
        logo={null}
      />
      <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
        <SideNavigation
          style={{ width: '220px', flexShrink: 0, height: '100%', overflowY: 'auto' }}
          onSelectionChange={(e) => {
            const path = e.detail?.item?.dataset?.path
            if (path) navigate(path)
          }}
        >
          <SideNavigationItem text="Dashboard" icon="home" data-path="/" />
          <SideNavigationItem text="Exceptions" icon="alert" data-path="/exceptions" />
          <SideNavigationItem text="Run History" icon="history" data-path="/runs" />
        </SideNavigation>
        <main style={{ flex: 1, overflowY: 'auto', padding: '0' }}>
          <Routes>
            <Route path="/" element={<DashboardHome />} />
            <Route path="/batch/:itemId" element={<BatchDetail />} />
            <Route path="/exceptions" element={<ExceptionsPage />} />
            <Route path="/runs" element={<RunHistoryPage />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppShell />
    </BrowserRouter>
  )
}
