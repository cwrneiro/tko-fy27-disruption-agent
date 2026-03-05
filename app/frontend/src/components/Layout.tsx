import {
  Factory,
  LayoutDashboard,
  AlertTriangle,
  MessageSquare,
  Wrench,
  Activity,
} from 'lucide-react';
import type { ViewType } from '../App';

interface LayoutProps {
  children: React.ReactNode;
  currentView: ViewType;
  onViewChange: (view: ViewType) => void;
}

const navItems: { id: ViewType; label: string; icon: React.ReactNode }[] = [
  { id: 'floor-map', label: 'Floor Map', icon: <Factory size={20} /> },
  { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={20} /> },
  { id: 'alerts', label: 'Alerts', icon: <AlertTriangle size={20} /> },
  { id: 'chat', label: 'AI Chat', icon: <MessageSquare size={20} /> },
  { id: 'plans', label: 'Plans', icon: <Wrench size={20} /> },
];

export default function Layout({ children, currentView, onViewChange }: LayoutProps) {
  return (
    <div className="flex h-screen overflow-hidden">
      {/* Sidebar */}
      <aside className="w-16 bg-slate-950 border-r border-slate-800 flex flex-col items-center py-4 gap-1 shrink-0">
        <div className="mb-4 p-2">
          <Activity size={24} className="text-blue-500" />
        </div>
        {navItems.map((item) => (
          <button
            key={item.id}
            onClick={() => onViewChange(item.id)}
            className={`w-12 h-12 rounded-lg flex items-center justify-center transition-all duration-150 group relative ${
              currentView === item.id
                ? 'bg-blue-600/20 text-blue-400'
                : 'text-slate-500 hover:text-slate-300 hover:bg-slate-800'
            }`}
            title={item.label}
          >
            {item.icon}
            <span className="absolute left-14 bg-slate-800 text-slate-200 text-xs px-2 py-1 rounded opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap pointer-events-none z-50 border border-slate-700">
              {item.label}
            </span>
          </button>
        ))}
      </aside>

      {/* Main area */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header */}
        <header className="h-14 bg-slate-950 border-b border-slate-800 flex items-center px-6 shrink-0">
          <h1 className="text-lg font-semibold text-slate-100 tracking-tight">
            Maintenance Control Tower
          </h1>
          <span className="ml-3 text-xs text-slate-500 font-mono bg-slate-800 px-2 py-0.5 rounded">
            {navItems.find((n) => n.id === currentView)?.label}
          </span>
          <div className="ml-auto flex items-center gap-3">
            <div className="flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              <span className="text-xs text-slate-400">Live</span>
            </div>
          </div>
        </header>

        {/* Content */}
        <main className="flex-1 overflow-auto p-6 bg-slate-900">
          {children}
        </main>
      </div>
    </div>
  );
}
