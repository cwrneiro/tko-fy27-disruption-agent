interface ProductionLine {
  production_line: string;
  avg_health_score: number;
  min_health_score: number;
  critical_machines: number;
  at_risk_machines: number;
  total_machines: number;
  risk_level: string;
}

interface Props {
  data: ProductionLine;
  name: string;
  product: string;
  isSelected: boolean;
  onClick: () => void;
}

function getRiskBadge(risk: string) {
  switch (risk) {
    case 'HIGH':
      return 'badge-critical';
    case 'MEDIUM':
      return 'badge-medium';
    case 'LOW':
      return 'badge-good';
    default:
      return 'badge-low';
  }
}

function getScoreBarColor(score: number): string {
  if (score >= 70) return 'bg-emerald-500';
  if (score >= 50) return 'bg-yellow-500';
  if (score >= 30) return 'bg-orange-500';
  return 'bg-red-500';
}

export default function ProductionLineCard({ data, name, product, isSelected, onClick }: Props) {
  const avg = typeof data.avg_health_score === 'string' ? parseFloat(data.avg_health_score) : (data.avg_health_score ?? 0);
  const min = typeof data.min_health_score === 'string' ? parseFloat(data.min_health_score) : (data.min_health_score ?? 0);

  return (
    <div
      onClick={onClick}
      className={`card cursor-pointer transition-all duration-150 hover:border-slate-500 ${
        isSelected ? 'border-blue-500 ring-1 ring-blue-500/30' : ''
      }`}
    >
      <div className="flex items-start justify-between mb-2">
        <div>
          <div className="text-xs font-mono text-slate-500">{data.production_line}</div>
          <div className="text-sm font-semibold text-slate-200 leading-tight">{name}</div>
        </div>
        <span className={`badge ${getRiskBadge(data.risk_level)}`}>
          {data.risk_level}
        </span>
      </div>

      <div className="text-[10px] text-slate-500 mb-3">{product}</div>

      {/* Health bar */}
      <div className="mb-2">
        <div className="flex justify-between text-[11px] mb-1">
          <span className="text-slate-400">Avg Health</span>
          <span className="font-bold text-slate-200">{avg.toFixed(0)}%</span>
        </div>
        <div className="w-full h-1.5 bg-slate-700 rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-500 ${getScoreBarColor(avg)}`}
            style={{ width: `${avg}%` }}
          />
        </div>
      </div>

      <div className="grid grid-cols-3 gap-1 text-center text-[10px]">
        <div>
          <div className="text-slate-500">Total</div>
          <div className="font-bold text-slate-300">{data.total_machines}</div>
        </div>
        <div>
          <div className="text-slate-500">Critical</div>
          <div className="font-bold text-red-400">{data.critical_machines}</div>
        </div>
        <div>
          <div className="text-slate-500">At Risk</div>
          <div className="font-bold text-orange-400">{data.at_risk_machines}</div>
        </div>
      </div>
    </div>
  );
}
