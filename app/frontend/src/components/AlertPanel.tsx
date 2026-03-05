import { useState, useCallback } from 'react';
import { useApi, postApi } from '../hooks/useApi';
import { AlertTriangle, Bell, CheckCircle, Clock, Filter } from 'lucide-react';

interface Alert {
  id: number;
  machine_id: string;
  severity: string;
  source: string;
  message: string;
  zone: string;
  acknowledged: boolean;
  created_at: string;
  acknowledged_at: string | null;
  machine_type?: string;
  production_line?: string;
  health_score?: number;
}

interface AlertsData {
  alerts: Alert[];
}

interface AlertSummary {
  severity: string;
  count: number;
  unacknowledged: number;
}

interface SummaryData {
  summary: AlertSummary[];
}

function getSeverityConfig(severity: string) {
  switch (severity) {
    case 'CRITICAL':
      return { bg: 'bg-red-500/10', border: 'border-red-500/30', text: 'text-red-400', icon: <AlertTriangle size={16} className="text-red-400" /> };
    case 'HIGH':
      return { bg: 'bg-orange-500/10', border: 'border-orange-500/30', text: 'text-orange-400', icon: <AlertTriangle size={16} className="text-orange-400" /> };
    case 'MEDIUM':
      return { bg: 'bg-yellow-500/10', border: 'border-yellow-500/30', text: 'text-yellow-400', icon: <Bell size={16} className="text-yellow-400" /> };
    case 'LOW':
      return { bg: 'bg-blue-500/10', border: 'border-blue-500/30', text: 'text-blue-400', icon: <Bell size={16} className="text-blue-400" /> };
    default:
      return { bg: 'bg-slate-500/10', border: 'border-slate-500/30', text: 'text-slate-400', icon: <Bell size={16} className="text-slate-400" /> };
  }
}

function timeAgo(dateStr: string): string {
  const now = new Date();
  const date = new Date(dateStr);
  const diffMs = now.getTime() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return 'just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  return `${diffDays}d ago`;
}

export default function AlertPanel() {
  const [severityFilter, setSeverityFilter] = useState<string>('');
  const [zoneFilter, setZoneFilter] = useState<string>('');
  const [showAcknowledged, setShowAcknowledged] = useState(false);

  const queryParams = new URLSearchParams();
  if (severityFilter) queryParams.set('severity', severityFilter);
  if (zoneFilter) queryParams.set('zone', zoneFilter);
  if (!showAcknowledged) queryParams.set('acknowledged', 'false');
  const qs = queryParams.toString() ? `?${queryParams.toString()}` : '';

  const { data, loading, refetch } = useApi<AlertsData>(`/alerts${qs}`, { pollInterval: 5000 });
  const { data: summaryData } = useApi<SummaryData>('/alerts/summary', { pollInterval: 10000 });

  const alerts = data?.alerts || [];
  const summary = summaryData?.summary || [];

  const handleAcknowledge = useCallback(async (alertId: number) => {
    try {
      await postApi(`/alerts/${alertId}/acknowledge`, {});
      await refetch();
    } catch (err) {
      console.error('Failed to acknowledge alert:', err);
    }
  }, [refetch]);

  return (
    <div className="flex gap-4 h-full">
      {/* Alert list */}
      <div className="flex-1 flex flex-col">
        {/* Summary cards */}
        <div className="grid grid-cols-4 gap-3 mb-4">
          {['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((sev) => {
            const s = summary.find((x) => x.severity === sev);
            const config = getSeverityConfig(sev);
            return (
              <button
                key={sev}
                onClick={() => setSeverityFilter(severityFilter === sev ? '' : sev)}
                className={`card flex items-center gap-3 cursor-pointer transition-all ${
                  severityFilter === sev ? 'ring-1 ring-blue-500 border-blue-500' : ''
                }`}
              >
                {config.icon}
                <div>
                  <div className={`text-lg font-bold ${config.text}`}>
                    {s?.unacknowledged ?? 0}
                  </div>
                  <div className="text-[10px] text-slate-500 uppercase">{sev}</div>
                </div>
              </button>
            );
          })}
        </div>

        {/* Filters */}
        <div className="flex items-center gap-2 mb-3">
          <Filter size={14} className="text-slate-500" />
          <select
            value={zoneFilter}
            onChange={(e) => setZoneFilter(e.target.value)}
            className="bg-slate-800 border border-slate-700 rounded text-xs text-slate-300 px-2 py-1"
          >
            <option value="">All Zones</option>
            <option value="Zone A">Zone A</option>
            <option value="Zone B">Zone B</option>
            <option value="Zone C">Zone C</option>
            <option value="Zone D">Zone D</option>
            <option value="Zone E">Zone E</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-400 ml-2">
            <input
              type="checkbox"
              checked={showAcknowledged}
              onChange={(e) => setShowAcknowledged(e.target.checked)}
              className="rounded border-slate-600 bg-slate-800"
            />
            Show acknowledged
          </label>
          {(severityFilter || zoneFilter) && (
            <button
              onClick={() => { setSeverityFilter(''); setZoneFilter(''); }}
              className="text-xs text-blue-400 hover:text-blue-300 ml-auto"
            >
              Clear filters
            </button>
          )}
        </div>

        {/* Alert list */}
        <div className="flex-1 overflow-y-auto space-y-2">
          {loading && !data ? (
            <div className="flex items-center justify-center py-12">
              <div className="animate-spin rounded-full h-6 w-6 border-2 border-blue-500 border-t-transparent" />
            </div>
          ) : alerts.length === 0 ? (
            <div className="text-center py-12 text-slate-500">
              <CheckCircle size={32} className="mx-auto mb-2 text-emerald-500" />
              <p className="text-sm">No active alerts</p>
            </div>
          ) : (
            alerts.map((alert) => {
              const config = getSeverityConfig(alert.severity);
              return (
                <div
                  key={alert.id}
                  className={`${config.bg} border ${config.border} rounded-lg p-3 ${
                    alert.acknowledged ? 'opacity-50' : ''
                  }`}
                >
                  <div className="flex items-start gap-3">
                    {config.icon}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className={`badge badge-${alert.severity.toLowerCase()}`}>
                          {alert.severity}
                        </span>
                        <span className="font-mono text-xs font-bold text-slate-300">
                          {alert.machine_id}
                        </span>
                        <span className="text-[10px] text-slate-500">{alert.zone}</span>
                        {alert.machine_type && (
                          <span className="text-[10px] text-slate-600">{alert.machine_type}</span>
                        )}
                      </div>
                      <p className="text-sm text-slate-300 leading-snug mb-1">
                        {alert.message}
                      </p>
                      <div className="flex items-center gap-3 text-[10px] text-slate-500">
                        <span className="flex items-center gap-1">
                          <Clock size={10} />
                          {alert.created_at ? timeAgo(alert.created_at) : 'unknown'}
                        </span>
                        <span>Source: {alert.source}</span>
                        {alert.health_score !== undefined && alert.health_score !== null && (
                          <span>Health: {typeof alert.health_score === 'number' ? alert.health_score.toFixed(0) : alert.health_score}%</span>
                        )}
                      </div>
                    </div>
                    {!alert.acknowledged && (
                      <button
                        onClick={() => handleAcknowledge(alert.id)}
                        className="shrink-0 text-xs text-slate-400 hover:text-emerald-400 border border-slate-600 hover:border-emerald-500/30 px-2 py-1 rounded transition-colors"
                      >
                        Ack
                      </button>
                    )}
                    {alert.acknowledged && (
                      <CheckCircle size={16} className="text-emerald-500/50 shrink-0" />
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
