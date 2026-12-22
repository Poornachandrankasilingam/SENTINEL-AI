import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Cpu, Database, DownloadCloud, RotateCcw, Shield, UserPlus } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { GraphicsQuality } from "../lib/sentinelCoreState";
import type { BackupManifest, RoleType, SystemStatus, User } from "../lib/types";

interface SettingsPageProps {
  api: SentinelApiClient;
  currentUser: User;
  graphicsQuality: GraphicsQuality;
  reducedMotion: boolean;
  ttsEnabled: boolean;
  onChangeGraphicsQuality: (q: GraphicsQuality) => void;
  onToggleReducedMotion: (val: boolean) => void;
  onToggleTts: (val: boolean) => void;
}

export function SettingsPage({
  api,
  currentUser,
  graphicsQuality,
  reducedMotion,
  ttsEnabled,
  onChangeGraphicsQuality,
  onToggleReducedMotion,
  onToggleTts
}: SettingsPageProps) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [backups, setBackups] = useState<BackupManifest[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [newUsername, setNewUsername] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState<RoleType>("analyst");

  const isAdmin = currentUser.role === "admin";
  const canViewBackups = currentUser.role === "admin" || currentUser.role === "analyst";

  const loadData = useCallback(async () => {
    try {
      const sys = await api.systemStatus();
      setStatus(sys);
      if (canViewBackups) {
        setBackups(await api.listBackups());
      }
      if (isAdmin) {
        setUsers(await api.listUsers());
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to load system settings.");
    }
  }, [api, canViewBackups, isAdmin]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreateBackup() {
    setError(null);
    setMessage(null);
    try {
      const manifest = await api.createBackup("console");
      setMessage(`Created verified backup: ${manifest.filename}`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Backup failed.");
    }
  }

  async function handleRestoreBackup(filename: string) {
    setError(null);
    setMessage(null);
    try {
      const result = await api.restoreBackup(filename);
      setMessage(`Restored database from ${result.restored_from}`);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Restore failed.");
    }
  }

  async function handleCreateUser(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const created = await api.createUser({
        username: newUsername.trim(),
        full_name: newFullName.trim(),
        password: newPassword,
        role: newRole
      });
      setMessage(`Created ${created.role} account '${created.username}'.`);
      setNewUsername("");
      setNewFullName("");
      setNewPassword("");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "User creation failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="glow-text font-display text-lg font-bold tracking-[0.14em] text-white">
          Platform Settings &amp; Security Diagnostics
        </h1>
        <p className="mt-1 text-xs text-slate-400">
          Configure 3D HUD graphics, voice assistant, local database backups, encryption health, and RBAC accounts.
        </p>
      </div>

      {message && (
        <div className="rounded-xl border border-sentinel-emerald/40 bg-sentinel-emerald/10 px-4 py-2.5 text-xs text-sentinel-emerald">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-sentinel-crimson/40 bg-sentinel-crimson/10 px-4 py-2.5 text-xs text-red-200">
          {error}
        </div>
      )}

      {/* 3D & Voice HUD Preferences */}
      <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/70 p-5">
        <div className="flex items-center gap-2 font-display text-xs font-semibold uppercase tracking-wider text-white">
          <Cpu className="h-4 w-4 text-sentinel-cyan" />
          <span>3D Command Centre &amp; Voice HUD Preferences</span>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-3 text-xs">
          <div className="flex items-center justify-between rounded-lg border border-white/10 bg-navy-950/70 p-3">
            <div>
              <div className="font-medium text-white">3D Graphics Quality</div>
              <div className="text-[11px] text-slate-400">Particle density &amp; pixel ratio</div>
            </div>
            <select
              value={graphicsQuality}
              onChange={(e) => onChangeGraphicsQuality(e.target.value as GraphicsQuality)}
              className="rounded-lg border border-sentinel-cyan/40 bg-navy-900 px-2.5 py-1 font-mono text-xs text-white"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>

          <label className="flex cursor-pointer items-center justify-between rounded-lg border border-white/10 bg-navy-950/70 p-3">
            <div>
              <div className="font-medium text-white">Reduced Motion</div>
              <div className="text-[11px] text-slate-400">Slows 3D orbit &amp; animations</div>
            </div>
            <input
              type="checkbox"
              checked={reducedMotion}
              onChange={(e) => onToggleReducedMotion(e.target.checked)}
              className="h-4 w-4 accent-sentinel-cyan"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between rounded-lg border border-white/10 bg-navy-950/70 p-3">
            <div>
              <div className="font-medium text-white">Voice Synthesis (TTS)</div>
              <div className="text-[11px] text-slate-400">Spoken command responses</div>
            </div>
            <input
              type="checkbox"
              checked={ttsEnabled}
              onChange={(e) => onToggleTts(e.target.checked)}
              className="h-4 w-4 accent-sentinel-cyan"
            />
          </label>
        </div>
      </div>

      {/* Runtime & Storage Diagnostics */}
      <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/70 p-5">
        <div className="flex items-center gap-2 font-display text-xs font-semibold uppercase tracking-wider text-white">
          <Shield className="h-4 w-4 text-sentinel-blue" />
          <span>Runtime &amp; Storage Diagnostics</span>
        </div>

        {status ? (
          <div className="mt-4 grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-3">
              <div className="text-slate-400">Database Engine</div>
              <div className="mt-1 font-mono text-slate-100">
                {status.database_dialect.toUpperCase()} ({status.database_connected ? "Connected" : "Offline"})
              </div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-3">
              <div className="text-slate-400">Credential Vault Encryption</div>
              <div className="mt-1 font-mono text-slate-100">
                {status.encryption_ready ? "Fernet + OS Keyring/DPAPI Ready" : "Unavailable"}
              </div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-3">
              <div className="text-slate-400">Raw Prompt Storage</div>
              <div className="mt-1 font-mono text-slate-100">
                {status.store_raw_prompts ? "Enabled (Opt-in)" : "Disabled (Privacy Safe)"}
              </div>
            </div>
            <div className="rounded-lg border border-white/10 bg-navy-950/60 p-3 sm:col-span-2 lg:col-span-3">
              <div className="text-slate-400">Local Data Directory</div>
              <div className="mt-1 truncate font-mono text-slate-200">{status.data_dir}</div>
            </div>
          </div>
        ) : (
          <div className="mt-4 text-xs text-slate-400">Loading diagnostics...</div>
        )}
      </div>

      {canViewBackups && (
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/70 p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-display text-xs font-semibold uppercase tracking-wider text-white">
              <Database className="h-4 w-4 text-sentinel-cyan" />
              <span>Database Backup &amp; Verified Restore</span>
            </div>
            {isAdmin && (
              <button
                type="button"
                onClick={handleCreateBackup}
                className="flex items-center gap-1.5 rounded-lg bg-sentinel-blue px-3 py-1.5 text-xs font-medium text-white transition hover:brightness-110"
              >
                <DownloadCloud className="h-3.5 w-3.5" />
                <span>Create Backup</span>
              </button>
            )}
          </div>

          <div className="mt-4 space-y-2">
            {backups.length === 0 ? (
              <div className="rounded-lg border border-dashed border-white/15 bg-navy-950/40 p-4 text-xs text-slate-400">
                No database backups created yet.
              </div>
            ) : (
              backups.map((b) => (
                <div
                  key={b.filename}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-white/10 bg-navy-950/60 px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <div className="font-mono text-slate-200">{b.filename}</div>
                    <div className="mt-0.5 font-mono text-[11px] text-slate-500">
                      {(b.size_bytes / 1024).toFixed(1)} KB • SHA256: {b.sha256.slice(0, 16)}...
                    </div>
                  </div>
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() => handleRestoreBackup(b.filename)}
                      className="flex items-center gap-1.5 rounded border border-sentinel-amber/30 bg-sentinel-amber/10 px-2.5 py-1 text-xs font-medium text-sentinel-amber hover:bg-sentinel-amber/20"
                    >
                      <RotateCcw className="h-3 w-3" />
                      <span>Restore</span>
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {isAdmin && (
        <div className="rounded-xl border border-sentinel-cyan/20 bg-navy-900/70 p-5">
          <div className="flex items-center gap-2 font-display text-xs font-semibold uppercase tracking-wider text-white">
            <UserPlus className="h-4 w-4 text-sentinel-emerald" />
            <span>Role-Based Access Control (Local Accounts)</span>
          </div>

          <form onSubmit={handleCreateUser} className="mt-4 grid gap-3 sm:grid-cols-5">
            <input
              type="text"
              required
              minLength={3}
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              placeholder="Username"
              className="rounded-lg border border-white/15 bg-navy-950 px-3 py-2 text-xs text-white focus:border-sentinel-cyan focus:outline-none"
            />
            <input
              type="text"
              required
              minLength={2}
              value={newFullName}
              onChange={(e) => setNewFullName(e.target.value)}
              placeholder="Full name"
              className="rounded-lg border border-white/15 bg-navy-950 px-3 py-2 text-xs text-white focus:border-sentinel-cyan focus:outline-none"
            />
            <input
              type="password"
              required
              minLength={10}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Password (min 10 chars)"
              className="rounded-lg border border-white/15 bg-navy-950 px-3 py-2 text-xs text-white focus:border-sentinel-cyan focus:outline-none"
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as RoleType)}
              className="rounded-lg border border-white/15 bg-navy-950 px-3 py-2 text-xs text-white focus:border-sentinel-cyan focus:outline-none"
            >
              <option value="analyst">analyst</option>
              <option value="viewer">viewer</option>
              <option value="admin">admin</option>
            </select>
            <button
              type="submit"
              className="rounded-lg bg-sentinel-emerald px-3 py-2 font-display text-xs font-bold text-navy-950 hover:brightness-110"
            >
              Add User
            </button>
          </form>

          <div className="mt-4 divide-y divide-white/10">
            {users.map((u) => (
              <div key={u.id} className="flex items-center justify-between py-2.5 text-xs">
                <div>
                  <span className="font-medium text-slate-100">{u.full_name}</span>{" "}
                  <span className="font-mono text-slate-400">(@{u.username})</span>
                </div>
                <span className="rounded bg-navy-950 px-2 py-0.5 font-mono text-[11px] uppercase text-sentinel-cyan">
                  {u.role}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
