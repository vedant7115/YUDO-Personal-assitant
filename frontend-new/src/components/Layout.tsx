import { useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard, MessageSquare, FileText, StickyNote, CalendarDays, Target, BookOpen,
  Settings, LogOut, MoreHorizontal, Activity,
} from 'lucide-react';
import { supabase } from '../lib/supabase';
import logo from '../assets/yudo-icon-main.webp';

const NAV = [
  { name: 'Dashboard', path: '/app/dashboard', icon: LayoutDashboard },
  { name: 'Ask YUDO', path: '/app/chat', icon: MessageSquare },
  { name: 'Daily Meter', path: '/app/meter', icon: Activity },
  { name: 'Documents', path: '/app/documents', icon: FileText },
  { name: 'Notes', path: '/app/notes', icon: StickyNote },
  { name: 'Timeline', path: '/app/timeline', icon: CalendarDays },
  { name: 'Goals', path: '/app/goals', icon: Target },
  { name: 'Journal', path: '/app/journal', icon: BookOpen },
  { name: 'Settings', path: '/app/settings', icon: Settings },
];

// Phones show the first four as tabs; the rest live under "More".
const PRIMARY_MOBILE = NAV.slice(0, 4);
const MORE_MOBILE = NAV.slice(4);

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
    isActive ? 'bg-accent/10 text-accent' : 'text-muted hover:bg-surface-2 hover:text-ink'
  }`;

export function Layout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [moreOpen, setMoreOpen] = useState(false);

  // Close the "More" menu whenever the page changes (adjusting state during
  // render, as React recommends, instead of setState inside an effect).
  const [lastPath, setLastPath] = useState(location.pathname);
  if (lastPath !== location.pathname) {
    setLastPath(location.pathname);
    setMoreOpen(false);
  }

  const handleLogout = async () => {
    await supabase.auth.signOut();
    navigate('/login');
  };

  const moreActive = MORE_MOBILE.some((n) => location.pathname.startsWith(n.path));

  return (
    <div className="flex h-[100dvh] overflow-hidden bg-bg text-ink">
      {/* Sidebar: tablet and desktop */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-line bg-surface p-3 md:flex">
        <div className="mb-6 flex items-center gap-2.5 px-2 pt-2">
          <img src={logo} alt="" className="h-8 w-8 rounded-lg object-cover" />
          <span className="font-headline text-lg font-bold tracking-tight">YUDO</span>
        </div>
        <nav className="flex-1 space-y-0.5">
          {NAV.map(({ name, path, icon: Icon }) => (
            <NavLink key={path} to={path} className={linkClass}>
              <Icon size={18} /> {name}
            </NavLink>
          ))}
        </nav>
        <button onClick={handleLogout} className="mt-2 flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-muted transition-colors hover:bg-surface-2 hover:text-ink">
          <LogOut size={18} /> Log out
        </button>
      </aside>

      {/* Page */}
      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-6xl px-4 pb-28 pt-6 sm:px-6 md:pb-10 md:pt-8 lg:px-10">
          <Outlet />
        </div>
      </main>

      {/* Bottom tab bar: phones */}
      <nav className="pb-safe fixed inset-x-0 bottom-0 z-40 border-t border-line bg-surface/95 backdrop-blur md:hidden">
        <div className="grid grid-cols-5 px-2 pt-2">
          {PRIMARY_MOBILE.map(({ name, path, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              className={({ isActive }) => `flex flex-col items-center gap-1 rounded-lg py-1 text-[11px] font-medium ${isActive ? 'text-accent' : 'text-muted'}`}
            >
              <Icon size={20} /> {name === 'Ask YUDO' ? 'Ask' : name === 'Daily Meter' ? 'Meter' : name === 'Dashboard' ? 'Today' : name}
            </NavLink>
          ))}
          <button
            onClick={() => setMoreOpen((v) => !v)}
            className={`flex flex-col items-center gap-1 rounded-lg py-1 text-[11px] font-medium ${moreActive || moreOpen ? 'text-accent' : 'text-muted'}`}
            aria-expanded={moreOpen}
          >
            <MoreHorizontal size={20} /> More
          </button>
        </div>
      </nav>

      {moreOpen && (
        <div className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={() => setMoreOpen(false)}>
          <div className="absolute inset-x-3 bottom-24 rounded-2xl border border-line bg-surface p-2 shadow-pop" onClick={(e) => e.stopPropagation()}>
            {MORE_MOBILE.map(({ name, path, icon: Icon }) => (
              <NavLink key={path} to={path} className={linkClass}>
                <Icon size={18} /> {name}
              </NavLink>
            ))}
            <button onClick={handleLogout} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-muted hover:bg-surface-2 hover:text-ink">
              <LogOut size={18} /> Log out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
