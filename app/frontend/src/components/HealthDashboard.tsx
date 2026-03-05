import { useState } from 'react';
import { useApi } from '../hooks/useApi';
import ProductionLineCard from './ProductionLineCard';
import { ArrowUpDown, Filter } from 'lucide-react';

interface Asset {
  machine_id: string;
  machine_type: string;
  production_line: string;
  zone: string;
  criticality: string;
  status: string;
  last_vibration: number | null;
  last_temperature: number | null;
  last_pressure: number | null;
  last_rpm: number | null;
  health_score: number | null;
  updated_at: string;
}

interface AssetsData {
  assets: Asset[];
}

interface ProductionLine {
  production_line: string;
  avg_health_score: number;
  min_health_score: number;
  critical_machines: number;
  at_risk_machines: number;
  total_machines: number;
  risk_level: string;
  date?: string;
}

interface PLData {
  production_lines: ProductionLine[];
}

const PL_NAMES: Record<string, { name: string; product: string }> = {
  'PL-001': { name: 'Assembly Line Alpha', product: 'Automotive Parts' },
  'PL-002': { name: 'Precision CNC Bay', product: 'Aerospace Components' },
  'PL-003': { name: 'Welding & Fabrication', product: 'Steel Structures' },
  'PL-004': { name: 'Packaging & QC', product: 'Consumer Goods' },
  'PL-005': { name: 'Electronics Assembly', product: 'Circuit Boards' },
};

function getStatusColor(status: string): string {
  switch (status) {
    case 'GOOD': return 'text-emerald-400';
    case 'FAIR': return 'text-yellow-400';
    case 'AT_RISK': return 'text-orange-400';
    case 'CRITICAL': return 'text-red-400';
    default: return 'text-slate-400';
  }
}

function getScoreColor(score: number | null): string {
  if (score === null) return 'text-slate-500';
  if (score >= 70) return 'text-emerald-400';
  if (score >= 50) return 'text-yellow-400';
  if (score >= 30) return 'text-orange-400';
  return 'text-red-400';
}

function HealthGauge({ score, size = 48 }: { score: number | null; size?: number }) {
  const val = score ?? 0;
  const radius = (size - 6) / 2;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (val / 100) * circumference;

  let color = '#10b981';
  if (val < 30) color = '#ef4444';
  else if (val < 50) color = '#f97316';
  else if (val < 70) color = '#eab308';

  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="#1e293b"
          strokeWidth={3}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={3}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          className="transition-all duration-500"
        />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center">
        <span className="text-xs font-bold" style={{ color }}>
          {score !== null ? score : '--'}
        </span>
      </div>
    </div>
  );
}

export default function HealthDashboard() {
  const { data: assetsData, loading: assetsLoading } = useApi<AssetsData>('/assets', { pollInterval: 15000 });
  const { data: plData } = useApi<PLData>('/production-lines', { pollInterval: 30000 });
  const [filterLine, setFilterLine] = useState<string>('');
  const [sortBy, setSortBy] = useState<'health_score' | 'machine_id' | 'criticality'>('health_score');
  const [sortAsc, setSortAsc] = useState(true);

  const assets = assetsData?.assets || [];
  const productionLines = plData?.production_lines || [];

  // Deduplicate production lines (take latest per line)
  const plMap = new Map<string, ProductionLine>();
  productionLines.forEach((pl) => {
    if (!plMap.has(pl.production_line)) {
      plMap.set(pl.production_line, pl);
    }
  });
  const uniquePLs = Array.from(plMap.values());

  let filtered = filterLine ? assets.filter((a) => a.production_line === filterLine) : assets;

  filtered = [...filtered].sort((a, b) => {
    let cmp = 0;
    if (sortBy === 'health_score') {
      cmp = (a.health_score ?? 0) - (b.health_score ?? 0);
    } else if (sortBy === 'machine_id') {
      cmp = a.machine_id.localeCompare(b.machine_id);
    } else {
      const critOrder: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 };
      cmp = (critOrder[a.criticality] ?? 3) - (critOrder[b.criticality] ?? 3);
    }
    return sortAsc ? cmp : -cmp;
  });

  const toggleSort = (field: typeof sortBy) => {
    if (sortBy === field) {
      setSortAsc(!sortAsc);
    } else {
      setSortBy(field);
      setSortAsc(field === 'health_score');
    }
  };

  if (assetsLoading && !assetsData) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="animate-spin rounded-full h-8 w-8 border-2 border-blue-500 border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Production Line Cards */}
      <div>
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-3">
          Production Lines
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3">
          {uniquePLs.map((pl) => (
            <ProductionLineCard
              key={pl.production_line}
              data={pl}
              name={PL_NAMES[pl.production_line]?.name || pl.production_line}
              product={PL_NAMES[pl.production_line]?.product || ''}
              isSelected={filterLine === pl.production_line}
              onClick={() =>
                setFilterLine(filterLine === pl.production_line ? '' : pl.production_line)
              }
            />
          ))}
        </div>
      </div>

      {/* Machine Health Cards */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider">
            Machine Health ({filtered.length})
          </h2>
          <div className="flex items-center gap-2">
            {filterLine && (
              <button
                onClick={() => setFilterLine('')}
                className="text-xs text-blue-400 hover:text-blue-300"
              >
                Clear filter
              </button>
            )}
            <button
              onClick={() => toggleSort('health_score')}
              className={`btn-secondary !py-1 !px-2 text-xs flex items-center gap-1 ${sortBy === 'health_score' ? 'border-blue-500' : ''}`}
            >
              <ArrowUpDown size={12} /> Health
            </button>
            <button
              onClick={() => toggleSort('criticality')}
              className={`btn-secondary !py-1 !px-2 text-xs flex items-center gap-1 ${sortBy === 'criticality' ? 'border-blue-500' : ''}`}
            >
              <Filter size={12} /> Criticality
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-3">
          {filtered.map((asset) => (
            <div
              key={asset.machine_id}
              className="card hover:border-slate-600 transition-colors"
            >
              <div className="flex items-start justify-between mb-2">
                <div>
                  <div className="font-mono font-bold text-sm text-slate-200">
                    {asset.machine_id}
                  </div>
                  <div className="text-xs text-slate-500">{asset.machine_type}</div>
                </div>
                <HealthGauge score={asset.health_score} />
              </div>

              <div className="flex items-center gap-2 mb-2">
                <span className={`badge badge-${asset.status?.toLowerCase().replace('_', '-') || 'low'}`}>
                  {asset.status || 'UNKNOWN'}
                </span>
                <span className="text-[10px] text-slate-500 font-mono">{asset.zone}</span>
                <span className={`text-[10px] font-medium ${
                  asset.criticality === 'HIGH' ? 'text-red-400' :
                  asset.criticality === 'MEDIUM' ? 'text-yellow-400' : 'text-slate-500'
                }`}>
                  {asset.criticality}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                <div className="flex justify-between">
                  <span className="text-slate-500">Vibration</span>
                  <span className="text-slate-300 font-mono">
                    {asset.last_vibration !== null ? `${Number(asset.last_vibration).toFixed(1)}` : '--'} mm/s
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Temp</span>
                  <span className="text-slate-300 font-mono">
                    {asset.last_temperature !== null ? `${Number(asset.last_temperature).toFixed(1)}` : '--'} C
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Pressure</span>
                  <span className="text-slate-300 font-mono">
                    {asset.last_pressure !== null ? `${Number(asset.last_pressure).toFixed(1)}` : '--'} bar
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">RPM</span>
                  <span className="text-slate-300 font-mono">
                    {asset.last_rpm !== null ? `${Number(asset.last_rpm).toFixed(0)}` : '--'}
                  </span>
                </div>
              </div>

              <div className="mt-2 text-[10px] text-slate-600 font-mono">
                {asset.production_line}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
