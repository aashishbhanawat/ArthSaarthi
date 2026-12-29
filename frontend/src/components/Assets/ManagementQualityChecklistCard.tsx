import React, { useCallback, useEffect, useState } from 'react';
import {
  getManagementQuality,
  saveManagementQuality,
} from '../../services/assetApi';
import {
  ManagementQualityChecklistInput,
  ManagementQualityChecklistResponse,
} from '../../types/asset';

interface Props {
  assetId: string;
}

const STATUS_BADGE: Record<string, string> = {
  PASS: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  WARN: 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300',
  FAIL: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  MISSING: 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300',
};

export const ManagementQualityChecklistCard: React.FC<Props> = ({ assetId }) => {
  const [data, setData] = useState<ManagementQualityChecklistResponse | null>(null);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [form, setForm] = useState<ManagementQualityChecklistInput>({});

  const load = useCallback(async () => {
    try {
      const res = await getManagementQuality(assetId);
      if (!res || !Array.isArray(res.items)) return;
      setData(res);
      setForm(res.inputs || {});
    } catch {
      // Non-fatal: forensics tab still renders
    }
  }, [assetId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    try {
      const res = await saveManagementQuality(assetId, form);
      setData(res);
      setForm(res.inputs || {});
      setEditing(false);
      setFeedback({ type: 'success', text: 'Management quality checklist saved.' });
    } catch {
      setFeedback({ type: 'error', text: 'Could not save management quality inputs.' });
    } finally {
      setSaving(false);
    }
  };

  if (!data) return null;

  return (
    <div className="p-5 rounded-xl bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-gray-900 dark:text-gray-100">
            Management Quality &amp; Governance Checklist (Annual Report)
          </h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Evaluated {data.evaluated_count}/{data.total_checks} checks
            {data.governance_score !== null && data.governance_score !== undefined
              ? ` • Governance Score: ${data.governance_score}/100`
              : ''}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setEditing((v) => !v)}
          className="btn btn-secondary text-xs self-start sm:self-auto"
        >
          {editing ? 'Cancel' : 'Edit Annual Report Inputs'}
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {data.items.map((item) => (
          <div
            key={item.key}
            className="p-3.5 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50/70 dark:bg-gray-900/40 space-y-1.5"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-gray-800 dark:text-gray-200">
                {item.label}
              </span>
              <span
                className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                  STATUS_BADGE[item.status] || STATUS_BADGE.MISSING
                }`}
              >
                {item.status}
              </span>
            </div>
            <p className="text-sm font-bold text-gray-900 dark:text-gray-100">
              {item.value_display}
            </p>
            <p className="text-[11px] text-gray-500 dark:text-gray-400">
              Rule: {item.threshold}
            </p>
          </div>
        ))}
      </div>

      {data.inputs.governance_notes && !editing && (
        <p className="text-xs text-gray-600 dark:text-gray-300 bg-gray-50 dark:bg-gray-900/40 p-3 rounded-lg">
          <strong>AGM / Governance Notes:</strong> {data.inputs.governance_notes}
        </p>
      )}

      {editing && (
        <form
          onSubmit={(e) => void handleSave(e)}
          className="p-4 rounded-lg bg-gray-50 dark:bg-gray-900/50 border border-gray-200 dark:border-gray-700 space-y-4"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs mb-1">MD/CEO Remuneration (% of PAT)</label>
              <input
                type="number"
                step="0.1"
                min={0}
                value={form.md_remuneration_pct_pat ?? ''}
                onChange={(e) =>
                  setForm({
                    ...form,
                    md_remuneration_pct_pat:
                      e.target.value === '' ? null : Number(e.target.value),
                  })
                }
                placeholder="e.g. 1.8"
                className="input w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">Independent Directors (%)</label>
              <input
                type="number"
                step="1"
                min={0}
                max={100}
                value={form.independent_directors_pct ?? ''}
                onChange={(e) =>
                  setForm({
                    ...form,
                    independent_directors_pct:
                      e.target.value === '' ? null : Number(e.target.value),
                  })
                }
                placeholder="e.g. 55"
                className="input w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">Audit Firm Tier</label>
              <select
                value={form.audit_firm_tier ?? ''}
                onChange={(e) =>
                  setForm({ ...form, audit_firm_tier: e.target.value || null })
                }
                className="input w-full text-sm"
              >
                <option value="">Not specified</option>
                <option value="BIG4_REPUTED">Big 4 / Reputed National</option>
                <option value="MID_TIER">Mid-Tier / Regional</option>
                <option value="QUALIFIED_OR_TURNOVER">Qualified / Frequent Turnover</option>
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1">Audit Firm Name (Optional)</label>
              <input
                type="text"
                value={form.audit_firm_name ?? ''}
                onChange={(e) =>
                  setForm({ ...form, audit_firm_name: e.target.value || null })
                }
                placeholder="e.g. Deloitte Haskins & Sells"
                className="input w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">RPT (% of Sales)</label>
              <input
                type="number"
                step="0.1"
                min={0}
                value={form.rpt_pct_sales ?? ''}
                onChange={(e) =>
                  setForm({
                    ...form,
                    rpt_pct_sales: e.target.value === '' ? null : Number(e.target.value),
                  })
                }
                placeholder="e.g. 2.1"
                className="input w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">Contingent Liabilities (% of Net Worth)</label>
              <input
                type="number"
                step="0.5"
                min={0}
                value={form.contingent_liab_pct_nw ?? ''}
                onChange={(e) =>
                  setForm({
                    ...form,
                    contingent_liab_pct_nw:
                      e.target.value === '' ? null : Number(e.target.value),
                  })
                }
                placeholder="e.g. 12.5"
                className="input w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">Subsidiaries Count</label>
              <input
                type="number"
                min={0}
                value={form.subsidiaries_count ?? ''}
                onChange={(e) =>
                  setForm({
                    ...form,
                    subsidiaries_count:
                      e.target.value === '' ? null : Number(e.target.value),
                  })
                }
                placeholder="e.g. 6"
                className="input w-full text-sm"
              />
            </div>
            <div>
              <label className="block text-xs mb-1">AGM / Governance Quality</label>
              <select
                value={form.agm_quality ?? ''}
                onChange={(e) =>
                  setForm({ ...form, agm_quality: e.target.value || null })
                }
                className="input w-full text-sm"
              >
                <option value="">Not specified</option>
                <option value="STRONG">Strong / Transparent</option>
                <option value="AVERAGE">Average</option>
                <option value="WEAK">Weak / Red Flags</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs mb-1">AGM &amp; Governance Notes</label>
            <textarea
              rows={2}
              value={form.governance_notes ?? ''}
              onChange={(e) =>
                setForm({ ...form, governance_notes: e.target.value || null })
              }
              placeholder="Observations on management candour, capital allocation, AGM Q&A..."
              className="input w-full text-sm"
            />
          </div>

          <button type="submit" disabled={saving} className="btn btn-primary text-xs">
            {saving ? 'Saving...' : 'Save Checklist'}
          </button>
        </form>
      )}
      {feedback && (
        <p
          className={`text-xs ${
            feedback.type === 'success'
              ? 'text-emerald-600 dark:text-emerald-400'
              : 'text-red-600 dark:text-red-400'
          }`}
        >
          {feedback.text}
        </p>
      )}
    </div>
  );
};
