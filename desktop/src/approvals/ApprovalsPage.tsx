import { useCallback, useEffect, useState } from "react";
import { Check, CheckSquare, Play, RotateCcw, ShieldAlert, X } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { ApprovalItem, ResponseActionItem, User } from "../lib/types";

interface ApprovalsPageProps {
  api: SentinelApiClient;
  currentUser: User;
}

export function ApprovalsPage({ api, currentUser }: ApprovalsPageProps) {
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [actions, setActions] = useState<ResponseActionItem[]>([]);
  const [confirmTarget, setConfirmTarget] = useState<ApprovalItem | null>(null);
  const [decisionNote, setDecisionNote] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = currentUser.role === "admin";

  const loadAll = useCallback(async () => {
    try {
      const [appRows, actRows] = await Promise.all([api.listApprovals(), api.listResponseActions()]);
      setApprovals(appRows);
      setActions(actRows);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load approval queue.");
    }
  }, [api]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleConfirmApprove() {
    if (!confirmTarget) return;
    setError(null);
    setMessage(null);
    try {
      await api.approveAction(confirmTarget.id, decisionNote || "Administrator approved containment action.");
      setMessage(`Approved action '${confirmTarget.proposed_action}'. Ready for authorized execution.`);
      setConfirmTarget(null);
      setDecisionNote("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Approval failed.");
    }
  }

  async function handleReject(approval: ApprovalItem) {
    setError(null);
    setMessage(null);
    try {
      await api.rejectAction(approval.id, "Rejected by security administrator.");
      setMessage(`Rejected proposed action '${approval.proposed_action}'.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Rejection failed.");
    }
  }

  async function handleExecute(actionId: string) {
    setError(null);
    setMessage(null);
    try {
      const res = await api.executeResponseAction(actionId);
      setMessage(`Executed '${res.action_type}' cleanly after backend verification.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Response execution failed.");
    }
  }

  async function handleRollback(actionId: string) {
    setError(null);
    setMessage(null);
    try {
      const res = await api.rollbackResponseAction(actionId);
      setMessage(`Rolled back '${res.action_type}' cleanly.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Rollback failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Human Approval Center</h1>
        <p className="mt-1 text-xs text-slate-400">
          Strict Human-in-the-Loop enforcement: no critical containment action executes without verified administrator approval.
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

      {confirmTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg rounded-xl border border-amber-500/40 bg-sentinel-panel p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-2.5 text-amber-300">
              <ShieldAlert className="h-5 w-5" />
              <h2 className="text-base font-semibold text-white">Confirm Critical Security Approval</h2>
            </div>
            <p className="text-xs text-slate-300">{confirmTarget.reason}</p>
            <div className="rounded-lg border border-sentinel-border bg-sentinel-bg p-3 font-mono text-[11px] text-slate-300">
              <div>Proposed Action: {confirmTarget.proposed_action}</div>
              <div>Risk Level: {confirmTarget.risk_level.toUpperCase()}</div>
              <div>Requesting Agent: {confirmTarget.requesting_agent}</div>
              <div>Expires: {new Date(confirmTarget.expires_at).toLocaleString()}</div>
            </div>
            <input
              type="text"
              value={decisionNote}
              onChange={(e) => setDecisionNote(e.target.value)}
              placeholder="Optional administrator justification note..."
              className="w-full rounded-lg border border-sentinel-border bg-sentinel-bg px-3 py-2 text-xs text-white"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmTarget(null)}
                className="rounded-lg border border-sentinel-border bg-sentinel-bg px-4 py-2 text-xs text-slate-300 hover:bg-sentinel-elevated"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleConfirmApprove()}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500"
              >
                Confirm Approval
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-sentinel-border bg-sentinel-panel p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <CheckSquare className="h-4 w-4 text-blue-400" />
          <span>Approval Queue ({approvals.length})</span>
        </div>

        {approvals.length === 0 ? (
          <div className="mt-4 rounded-lg border border-dashed border-sentinel-border bg-sentinel-bg/50 p-6 text-center text-xs text-slate-400">
            No pending or historical approvals.
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            {approvals.map((item) => {
              const linkedAction = actions.find((a) => a.id === item.response_action_id);
              return (
                <div
                  key={item.id}
                  className="rounded-lg border border-sentinel-border bg-sentinel-bg/60 p-4 text-xs space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-white">
                      {item.proposed_action} • <span className="font-mono text-slate-400">{item.requesting_agent}</span>
                    </div>
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-amber-300">
                        {item.risk_level}
                      </span>
                      <span className="rounded border border-sentinel-border px-2 py-0.5 uppercase text-slate-200">
                        {item.status}
                      </span>
                    </div>
                  </div>
                  <p className="text-slate-300">{item.reason}</p>
                  <div className="font-mono text-[11px] text-slate-400">
                    Expires: {new Date(item.expires_at).toLocaleString()}
                    {linkedAction && ` • Execution: ${linkedAction.execution_status}`}
                  </div>

                  {isAdmin && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {item.status === "pending" && (
                        <>
                          <button
                            type="button"
                            onClick={() => setConfirmTarget(item)}
                            className="flex items-center gap-1 rounded bg-emerald-600 px-3 py-1.5 text-[11px] font-medium text-white hover:bg-emerald-500"
                          >
                            <Check className="h-3.5 w-3.5" />
                            <span>Review &amp; Approve</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleReject(item)}
                            className="flex items-center gap-1 rounded border border-red-500/40 bg-red-500/10 px-3 py-1.5 text-[11px] font-medium text-red-300 hover:bg-red-500/20"
                          >
                            <X className="h-3.5 w-3.5" />
                            <span>Reject</span>
                          </button>
                        </>
                      )}

                      {item.status === "approved" && linkedAction?.execution_status === "approved" && (
                        <button
                          type="button"
                          onClick={() => void handleExecute(linkedAction.id)}
                          className="flex items-center gap-1 rounded bg-blue-600 px-3 py-1.5 text-[11px] font-medium text-white hover:bg-blue-500"
                        >
                          <Play className="h-3.5 w-3.5" />
                          <span>Execute Verified Action</span>
                        </button>
                      )}

                      {linkedAction?.execution_status === "executed" && linkedAction.rollback_supported && (
                        <button
                          type="button"
                          onClick={() => void handleRollback(linkedAction.id)}
                          className="flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-[11px] font-medium text-amber-300 hover:bg-amber-500/20"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          <span>Rollback Action</span>
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
