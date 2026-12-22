import { useCallback, useEffect, useState } from "react";
import { FolderLock, Save } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { SecurityPolicy, User } from "../lib/types";

interface PoliciesPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function PoliciesPage({ api, currentUser }: PoliciesPageProps) {
  const [policies, setPolicies] = useState<SecurityPolicy[]>([]);
  const [retentionDays, setRetentionDays] = useState(90);
  const [approvalTtl, setApprovalTtl] = useState(30);
  const [storeRawPrompts, setStoreRawPrompts] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = currentUser.role === "admin";

  const loadPolicies = useCallback(async () => {
    try {
      const rows = await api.listPolicies();
      setPolicies(rows);
      if (rows.length > 0) {
        const primary = rows[0];
        setRetentionDays(primary.retention_days);
        setApprovalTtl(Number(primary.config_json.approval_ttl_minutes ?? 30));
        setStoreRawPrompts(Boolean(primary.config_json.store_raw_prompts ?? false));
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load policies.");
    }
  }, [api]);

  useEffect(() => {
    void loadPolicies();
  }, [loadPolicies]);

  async function handleSave(policy: SecurityPolicy) {
    setError(null);
    setMessage(null);
    try {
      await api.updatePolicy(policy.id, {
        retention_days: retentionDays,
        config_json: {
          approval_ttl_minutes: approvalTtl,
          store_raw_prompts: storeRawPrompts
        }
      });
      setMessage(`Updated security policy '${policy.name}'.`);
      await loadPolicies();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to update policy.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Security Policies &amp; Risk Thresholds</h1>
        <p className="mt-1 text-xs text-slate-400">
          Configure retention windows, prompt privacy rules, Human-in-the-Loop TTL, and centralized risk scoring bands.
        </p>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      {policies.map((policy) => (
        <div key={policy.id} className="rounded-xl border border-sentinel-border bg-sentinel-panel p-6 space-y-5">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <FolderLock className="h-5 w-5 text-blue-400" />
              <div>
                <h2 className="text-sm font-semibold text-white">{policy.name}</h2>
                <p className="text-xs text-slate-400">{policy.description}</p>
              </div>
            </div>
            <span className="rounded bg-emerald-500/15 px-2.5 py-1 font-mono text-[11px] uppercase text-emerald-300">
              {policy.is_enabled ? "Active" : "Disabled"}
            </span>
          </div>

          <div className="grid gap-4 sm:grid-cols-3 text-xs">
            <div>
              <label className="mb-1 block text-slate-400">Data Retention (Days)</label>
              <input
                type="number"
                min={1}
                max={3650}
                disabled={!isAdmin}
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value))}
                className="w-full rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-slate-400">Approval Expiration TTL (Minutes)</label>
              <input
                type="number"
                min={5}
                max={1440}
                disabled={!isAdmin}
                value={approvalTtl}
                onChange={(e) => setApprovalTtl(Number(e.target.value))}
                className="w-full rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-white"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  disabled={!isAdmin}
                  checked={storeRawPrompts}
                  onChange={(e) => setStoreRawPrompts(e.target.checked)}
                />
                <span>Opt-in encrypted raw prompt capture</span>
              </label>
            </div>
          </div>

          <div className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-4 text-xs">
            <div className="font-semibold text-slate-200">Central Risk Classification Bands &amp; Weights</div>
            <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-slate-400">
              {JSON.stringify(policy.risk_thresholds_json, null, 2)}
            </pre>
          </div>

          {isAdmin && (
            <button
              type="button"
              onClick={() => void handleSave(policy)}
              className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-500"
            >
              <Save className="h-3.5 w-3.5" />
              <span>Save Policy Settings</span>
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
