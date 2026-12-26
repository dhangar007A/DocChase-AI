import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { ClipboardCheck, LayoutDashboard, LogOut, Users, FileCheck2 } from 'lucide-react'
import { clearAuthSession, getStoredFirmName, getStoredUserName } from '../api/client'

export function Layout() {
  const navigate = useNavigate()
  const firmName = getStoredFirmName()
  const userName = getStoredUserName()

  const handleLogout = () => {
    clearAuthSession()
    navigate('/login')
  }

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
      isActive
        ? 'bg-brand text-white shadow-sm'
        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
    }`

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-6">
            <NavLink to="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand text-white">
                <FileCheck2 className="h-5 w-5" />
              </div>
              <div className="leading-tight">
                <div className="text-sm font-bold text-slate-900">DocChase AI</div>
                <div className="text-[11px] font-medium text-slate-500">{firmName}</div>
              </div>
            </NavLink>

            <nav className="flex items-center gap-1">
              <NavLink to="/" end className={navClass}>
                <LayoutDashboard className="h-4 w-4" /> Dashboard
              </NavLink>
              <NavLink to="/review" className={navClass}>
                <ClipboardCheck className="h-4 w-4" /> Review Queue
              </NavLink>
              <NavLink to="/clients" className={navClass}>
                <Users className="h-4 w-4" /> Clients
              </NavLink>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {userName && <span className="hidden text-xs font-medium text-slate-500 sm:inline">{userName}</span>}
            <button
              onClick={handleLogout}
              className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" /> Logout
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
