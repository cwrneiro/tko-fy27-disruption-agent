import { useState } from 'react';
import { useApi } from '../hooks/useApi';
import { AlertTriangle, X, Cpu } from 'lucide-react';

interface Machine {
  machine_id: string;
  machine_type: string;
  status: string;
  health_score: number;
  criticality: string;
}

interface Zone {
  zone: string;
  name: string;
  production_line: string;
  product: string;
  avg_health_score: number;
  status: string;
  total_machines: number;
  critical_count: number;
  at_risk_count: number;
  active_alerts: number;
  machines: Machine[];
}

interface FloorMapData {
  zones: Record<string, Zone>;
}

const ZONE_LAYOUT: { key: string; x: number; y: number; w: number; h: number }[] = [
  { key: 'Zone A', x: 20, y: 20, w: 340, h: 220 },
  { key: 'Zone B', x: 380, y: 20, w: 340, h: 220 },
  { key: 'Zone C', x: 740, y: 20, w: 340, h: 220 },
  { key: 'Zone D', x: 20, y: 260, w: 520, h: 220 },
  { key: 'Zone E', x: 560, y: 260, w: 520, h: 220 },
];

function getStatusColor(status: string): string {
  switch (status) {
    case 'GOOD': return '#10b981';
    case 'FAIR': return '#eab308';
    case 'AT_RISK': return '#f97316';
    case 'CRITICAL': return '#ef4444';
    default: return '#64748b';
  }
}

function getStatusBg(status: string): string {
  switch (status) {
    case 'GOOD': return 'rgba(16,185,129,0.1)';
    case 'FAIR': return 'rgba(234,179,8,0.1)';
    case 'AT_RISK': return 'rgba(249,115,22,0.1)';
    case 'CRITICAL': return 'rgba(239,68,68,0.15)';
    default: return 'rgba(100,116,139,0.1)';
  }
}

function getMachineColor(status: string): string {
  switch (status) {
    case 'GOOD': return '#10b981';
    case 'FAIR': return '#eab308';
    case 'AT_RISK': return '#f97316';
    case 'CRITICAL': return '#ef4444';
    default: return '#64748b';
  }
}

export default function FloorMap() {
  const { data, loading } = useApi<FloorMapData>('/floor-map', { pollInterval: 10000 });
  const [selectedZone, setSelectedZone] = useState<Zone | null>(null);

  if (loading && !data) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="animate-spin rounded-full h-8 w-8 border-2 border-blue-500 border-t-transparent" />
      </div>
    );
  }

  const zones = data?.zones || {};

  return (
    <div className="h-full flex gap-4">
      {/* SVG Floor Map */}
      <div className="flex-1 card overflow-hidden">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">Factory Floor</h2>
          <div className="flex items-center gap-4 text-xs text-slate-400">
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-sm bg-emerald-500/30 border border-emerald-500" /> Good</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-sm bg-yellow-500/30 border border-yellow-500" /> Fair</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-sm bg-orange-500/30 border border-orange-500" /> At Risk</span>
            <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-sm bg-red-500/30 border border-red-500" /> Critical</span>
          </div>
        </div>
        <svg viewBox="0 0 1100 500" className="w-full h-auto">
          {/* Grid background */}
          <defs>
            <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
              <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#1e293b" strokeWidth="0.5" />
            </pattern>
          </defs>
          <rect width="1100" height="500" fill="#0f172a" rx="8" />
          <rect width="1100" height="500" fill="url(#grid)" rx="8" />

          {ZONE_LAYOUT.map((layout) => {
            const zone = zones[layout.key];
            if (!zone) return null;
            const color = getStatusColor(zone.status);
            const bg = getStatusBg(zone.status);

            return (
              <g
                key={layout.key}
                onClick={() => setSelectedZone(zone)}
                className="cursor-pointer"
              >
                {/* Zone rectangle */}
                <rect
                  x={layout.x}
                  y={layout.y}
                  width={layout.w}
                  height={layout.h}
                  rx={6}
                  fill={bg}
                  stroke={color}
                  strokeWidth={2}
                  opacity={0.9}
                />

                {/* Zone label */}
                <text x={layout.x + 10} y={layout.y + 22} fill={color} fontSize={13} fontWeight="bold">
                  {zone.zone} - {zone.name}
                </text>
                <text x={layout.x + 10} y={layout.y + 38} fill="#94a3b8" fontSize={10}>
                  {zone.production_line} | {zone.product}
                </text>

                {/* Health score */}
                <text x={layout.x + layout.w - 10} y={layout.y + 25} fill={color} fontSize={22} fontWeight="bold" textAnchor="end">
                  {zone.avg_health_score}
                </text>
                <text x={layout.x + layout.w - 10} y={layout.y + 38} fill="#64748b" fontSize={9} textAnchor="end">
                  Health
                </text>

                {/* Machine dots */}
                {zone.machines.map((machine, idx) => {
                  const cols = 5;
                  const row = Math.floor(idx / cols);
                  const col = idx % cols;
                  const mx = layout.x + 20 + col * ((layout.w - 40) / cols);
                  const my = layout.y + 60 + row * 35;
                  const mColor = getMachineColor(machine.status);

                  return (
                    <g key={machine.machine_id}>
                      <rect
                        x={mx}
                        y={my}
                        width={50}
                        height={24}
                        rx={4}
                        fill={`${mColor}22`}
                        stroke={mColor}
                        strokeWidth={1}
                      />
                      <text x={mx + 25} y={my + 10} fill={mColor} fontSize={8} textAnchor="middle" fontWeight="bold">
                        {machine.machine_id}
                      </text>
                      <text x={mx + 25} y={my + 19} fill="#94a3b8" fontSize={7} textAnchor="middle">
                        {machine.health_score}%
                      </text>
                    </g>
                  );
                })}

                {/* Alert indicator */}
                {zone.active_alerts > 0 && (
                  <g>
                    <circle cx={layout.x + layout.w - 20} cy={layout.y + layout.h - 20} r={12} fill="#ef444466" />
                    <text x={layout.x + layout.w - 20} y={layout.y + layout.h - 16} fill="#ef4444" fontSize={10} textAnchor="middle" fontWeight="bold">
                      {zone.active_alerts}
                    </text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>
      </div>

      {/* Zone Detail Panel */}
      {selectedZone && (
        <div className="w-80 card overflow-y-auto shrink-0">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold text-slate-200">{selectedZone.name}</h3>
            <button onClick={() => setSelectedZone(null)} className="text-slate-500 hover:text-slate-300">
              <X size={18} />
            </button>
          </div>

          <div className="space-y-3 mb-4">
            <div className="flex justify-between text-sm">
              <span className="text-slate-400">Production Line</span>
              <span className="text-slate-200 font-mono">{selectedZone.production_line}</span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-slate-400">Product</span>
              <span className="text-slate-200">{selectedZone.product}</span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-slate-400">Avg Health</span>
              <span className="font-bold" style={{ color: getStatusColor(selectedZone.status) }}>
                {selectedZone.avg_health_score}%
              </span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-slate-400">Status</span>
              <span className={`badge badge-${selectedZone.status.toLowerCase().replace('_', '-')}`}>
                {selectedZone.status}
              </span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-slate-400">Active Alerts</span>
              <span className="text-red-400 font-bold">{selectedZone.active_alerts}</span>
            </div>
          </div>

          <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">
            Machines ({selectedZone.total_machines})
          </h4>
          <div className="space-y-1.5">
            {selectedZone.machines.map((m) => (
              <div
                key={m.machine_id}
                className="flex items-center gap-2 p-2 rounded bg-slate-900/50 border border-slate-700/50"
              >
                <Cpu size={14} style={{ color: getMachineColor(m.status) }} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono font-bold text-slate-200">{m.machine_id}</span>
                    <span className="text-xs font-bold" style={{ color: getMachineColor(m.status) }}>
                      {m.health_score}%
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-500">{m.machine_type}</div>
                </div>
                {m.status === 'CRITICAL' && <AlertTriangle size={12} className="text-red-400 shrink-0" />}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
