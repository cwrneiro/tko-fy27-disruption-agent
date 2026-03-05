import { useState, useCallback } from 'react';
import { useApi, postApi } from '../hooks/useApi';
import {
  Wrench,
  Clock,
  DollarSign,
  ChevronDown,
  ChevronUp,
  Plus,
  X,
  Loader2,
  AlertTriangle,
  Package,
  CheckCircle2,
} from 'lucide-react';

interface Step {
  order: number;
  action: string;
  duration_minutes: number;
  requires_shutdown: boolean;
  tools_needed: string[];
}

interface Part {
  part_name: string;
  part_number: string;
  supplier: string;
  lead_time_days: number;
  cost_usd: number;
}

interface Plan {
  id: number;
  machine_id: string;
  diagnosis: string;
  steps: Step[] | string;
  alternative_parts: Part[] | string;
  estimated_downtime_hours: number;
  estimated_cost_usd: number;
  shutdown_cost_usd: number;
  created_at: string;
  machine_type?: string;
  production_line?: string;
  zone?: string;
}

interface PlansData {
  plans: Plan[];
}

interface Asset {
  machine_id: string;
  machine_type: string;
  production_line: string;
  status: string;
}

interface AssetsData {
  assets: Asset[];
}

function parseJsonField<T>(value: T | string): T {
  if (typeof value === 'string') {
    try {
      return JSON.parse(value);
    } catch {
      return [] as unknown as T;
    }
  }
  return value;
}

function PlanCard({ plan }: { plan: Plan }) {
  const [expanded, setExpanded] = useState(false);
  const steps: Step[] = parseJsonField(plan.steps) || [];
  const parts: Part[] = parseJsonField(plan.alternative_parts) || [];

  return (
    <div className="card">
      <div
        className="flex items-start justify-between cursor-pointer"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-1">
            <span className="font-mono font-bold text-sm text-slate-200">{plan.machine_id}</span>
            {plan.machine_type && (
              <span className="text-xs text-slate-500">{plan.machine_type}</span>
            )}
            {plan.production_line && (
              <span className="text-[10px] text-slate-600 font-mono">{plan.production_line}</span>
            )}
          </div>
          <p className="text-sm text-slate-300 leading-snug">{plan.diagnosis}</p>
        </div>
        <div className="flex items-center gap-3 shrink-0 ml-4">
          <div className="text-right">
            <div className="flex items-center gap-1 text-xs text-slate-400">
              <Clock size={12} />
              {plan.estimated_downtime_hours}h
            </div>
            <div className="flex items-center gap-1 text-xs text-emerald-400">
              <DollarSign size={12} />
              ${typeof plan.estimated_cost_usd === 'number' ? plan.estimated_cost_usd.toLocaleString() : plan.estimated_cost_usd}
            </div>
          </div>
          {expanded ? <ChevronUp size={16} className="text-slate-500" /> : <ChevronDown size={16} className="text-slate-500" />}
        </div>
      </div>

      {expanded && (
        <div className="mt-4 space-y-4">
          {/* Steps */}
          <div>
            <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2 flex items-center gap-1.5">
              <Wrench size={12} /> Recovery Steps
            </h4>
            <div className="space-y-2">
              {steps.map((step, idx) => (
                <div
                  key={idx}
                  className="flex gap-3 p-2 rounded bg-slate-900/50 border border-slate-700/50"
                >
                  <div className="w-6 h-6 rounded-full bg-blue-600/20 border border-blue-500/30 flex items-center justify-center shrink-0 text-xs font-bold text-blue-400">
                    {step.order || idx + 1}
                  </div>
                  <div className="flex-1">
                    <p className="text-sm text-slate-300">{step.action}</p>
                    <div className="flex items-center gap-3 mt-1 text-[10px] text-slate-500">
                      <span className="flex items-center gap-1">
                        <Clock size={10} /> {step.duration_minutes} min
                      </span>
                      {step.requires_shutdown && (
                        <span className="flex items-center gap-1 text-orange-400">
                          <AlertTriangle size={10} /> Requires shutdown
                        </span>
                      )}
                      {step.tools_needed && step.tools_needed.length > 0 && (
                        <span>Tools: {step.tools_needed.join(', ')}</span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Parts */}
          {parts.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2 flex items-center gap-1.5">
                <Package size={12} /> Alternative Parts
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-slate-500 border-b border-slate-700">
                      <th className="text-left py-1 pr-3">Part</th>
                      <th className="text-left py-1 pr-3">Part #</th>
                      <th className="text-left py-1 pr-3">Supplier</th>
                      <th className="text-right py-1 pr-3">Lead Time</th>
                      <th className="text-right py-1">Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {parts.map((part, idx) => (
                      <tr key={idx} className="text-slate-300 border-b border-slate-800">
                        <td className="py-1.5 pr-3">{part.part_name}</td>
                        <td className="py-1.5 pr-3 font-mono text-slate-400">{part.part_number}</td>
                        <td className="py-1.5 pr-3">{part.supplier}</td>
                        <td className="py-1.5 pr-3 text-right">{part.lead_time_days}d</td>
                        <td className="py-1.5 text-right text-emerald-400">${part.cost_usd}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Cost summary */}
          <div className="flex gap-4 p-3 bg-slate-900/50 rounded border border-slate-700/50">
            <div>
              <div className="text-[10px] text-slate-500 uppercase">Repair Cost</div>
              <div className="text-sm font-bold text-emerald-400">
                ${typeof plan.estimated_cost_usd === 'number' ? plan.estimated_cost_usd.toLocaleString() : plan.estimated_cost_usd}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-slate-500 uppercase">Downtime</div>
              <div className="text-sm font-bold text-yellow-400">{plan.estimated_downtime_hours}h</div>
            </div>
            <div>
              <div className="text-[10px] text-slate-500 uppercase">Shutdown Cost</div>
              <div className="text-sm font-bold text-red-400">
                ${typeof plan.shutdown_cost_usd === 'number' ? plan.shutdown_cost_usd.toLocaleString() : plan.shutdown_cost_usd}
              </div>
            </div>
          </div>

          <div className="text-[10px] text-slate-600">
            Generated: {plan.created_at ? new Date(plan.created_at).toLocaleString() : 'Unknown'}
          </div>
        </div>
      )}
    </div>
  );
}

export default function RecoveryPlan() {
  const { data, loading, refetch } = useApi<PlansData>('/recovery-plans');
  const { data: assetsData } = useApi<AssetsData>('/assets');
  const [showModal, setShowModal] = useState(false);
  const [selectedMachine, setSelectedMachine] = useState('');
  const [symptoms, setSymptoms] = useState('');
  const [generating, setGenerating] = useState(false);

  const plans = data?.plans || [];
  const assets = assetsData?.assets || [];

  const handleGenerate = useCallback(async () => {
    if (!selectedMachine || !symptoms.trim()) return;
    setGenerating(true);
    try {
      await postApi('/recovery-plans', {
        machine_id: selectedMachine,
        symptoms: symptoms.trim(),
      });
      await refetch();
      setShowModal(false);
      setSelectedMachine('');
      setSymptoms('');
    } catch (err) {
      console.error('Failed to generate plan:', err);
    } finally {
      setGenerating(false);
    }
  }, [selectedMachine, symptoms, refetch]);

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider">
            Recovery Plans ({plans.length})
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            AI-generated maintenance and recovery procedures
          </p>
        </div>
        <button onClick={() => setShowModal(true)} className="btn-primary flex items-center gap-2 text-sm">
          <Plus size={16} /> Generate New Plan
        </button>
      </div>

      {/* Plans list */}
      <div className="flex-1 overflow-y-auto space-y-3">
        {loading && !data ? (
          <div className="flex items-center justify-center py-12">
            <div className="animate-spin rounded-full h-6 w-6 border-2 border-blue-500 border-t-transparent" />
          </div>
        ) : plans.length === 0 ? (
          <div className="text-center py-12 text-slate-500">
            <Wrench size={32} className="mx-auto mb-2 text-slate-600" />
            <p className="text-sm">No recovery plans generated yet</p>
            <p className="text-xs mt-1">Click "Generate New Plan" to create one</p>
          </div>
        ) : (
          plans.map((plan) => <PlanCard key={plan.id} plan={plan} />)
        )}
      </div>

      {/* Generate Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
          <div className="bg-slate-800 border border-slate-700 rounded-xl p-6 w-full max-w-md shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold text-slate-200">Generate Recovery Plan</h3>
              <button onClick={() => setShowModal(false)} className="text-slate-500 hover:text-slate-300">
                <X size={20} />
              </button>
            </div>

            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Machine</label>
                <select
                  value={selectedMachine}
                  onChange={(e) => setSelectedMachine(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-blue-500"
                >
                  <option value="">Select a machine...</option>
                  {assets.map((a) => (
                    <option key={a.machine_id} value={a.machine_id}>
                      {a.machine_id} - {a.machine_type} ({a.production_line}) [{a.status}]
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">
                  Symptoms / Issue Description
                </label>
                <textarea
                  value={symptoms}
                  onChange={(e) => setSymptoms(e.target.value)}
                  placeholder="Describe the observed symptoms, unusual readings, or issues..."
                  rows={4}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-blue-500 resize-none"
                />
              </div>

              <div className="flex gap-2 justify-end">
                <button
                  onClick={() => setShowModal(false)}
                  className="btn-secondary text-sm"
                  disabled={generating}
                >
                  Cancel
                </button>
                <button
                  onClick={handleGenerate}
                  disabled={!selectedMachine || !symptoms.trim() || generating}
                  className="btn-primary text-sm flex items-center gap-2 disabled:opacity-50"
                >
                  {generating ? (
                    <>
                      <Loader2 size={16} className="animate-spin" /> Generating...
                    </>
                  ) : (
                    <>
                      <CheckCircle2 size={16} /> Generate Plan
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
