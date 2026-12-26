import { Navigate, Route, Routes } from 'react-router-dom'
import { getAuthToken } from './api/client'
import { Layout } from './components/Layout'
import { ClientsPage } from './pages/ClientsPage'
import { DashboardPage } from './pages/DashboardPage'
import { LoginPage } from './pages/LoginPage'
import { MagicUploadPage } from './pages/MagicUploadPage'
import { ReviewWorkbenchPage } from './pages/ReviewWorkbenchPage'

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  if (!getAuthToken()) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/upload/:magicToken" element={<MagicUploadPage />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<DashboardPage />} />
        <Route path="/review" element={<ReviewWorkbenchPage />} />
        <Route path="/clients" element={<ClientsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
