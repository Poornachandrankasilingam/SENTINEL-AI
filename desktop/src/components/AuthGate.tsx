import { useState, type FormEvent } from "react";
import { Lock, UserPlus } from "lucide-react";
import type { SentinelApiClient } from "../lib/api";
import { ApiRequestError } from "../lib/api";
import type { AuthStatus, TokenResponse } from "../lib/types";

interface AuthGateProps {
  api: SentinelApiClient;
  authStatus: AuthStatus;
  onAuthenticated: (response: TokenResponse) => void;
}

export function AuthGate({ api, authStatus, onAuthenticated }: AuthGateProps) {
  const isSetup = !authStatus.initialized;
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (isSetup && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const result = isSetup
        ? await api.setupAdmin({
            username: username.trim(),
            full_name: fullName.trim(),
            email: email.trim() || undefined,
            password
          })
        : await api.login({ username: username.trim(), password });

      onAuthenticated(result);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setError(err.message);
      } else {
        setError("Unable to reach SENTINEL AI local security backend.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="relative z-10 flex min-h-screen items-center justify-center px-4 py-10">
      <div className="glass-panel-strong w-full max-w-md rounded-2xl border border-sentinel-cyan/30 p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3.5">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-sentinel-cyan/50 bg-sentinel-cyan/10 text-sentinel-cyan shadow-[0_0_24px_rgba(0,240,255,0.2)]">
            <svg className="h-7 w-7" viewBox="0 0 64 64" fill="none">
              <polygon points="32,4 56,18 56,46 32,60 8,46 8,18" stroke="currentColor" strokeWidth="3" />
              <circle cx="32" cy="32" r="7" fill="currentColor" />
            </svg>
          </div>
          <div>
            <h1 className="glow-text font-display text-lg font-bold tracking-[0.2em] text-white">SENTINEL AI</h1>
            <p className="font-mono text-[11px] text-sentinel-cyan">
              {isSetup ? "Initial Local Administrator Provisioning" : "Authenticated Command Centre"}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-sentinel-crimson/40 bg-sentinel-crimson/10 px-3.5 py-2.5 text-xs text-red-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-slate-300" htmlFor="username">
              Username
            </label>
            <input
              id="username"
              type="text"
              required
              minLength={3}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="secadmin"
              className="w-full rounded-xl border border-sentinel-cyan/25 bg-navy-900/80 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-sentinel-cyan focus:outline-none"
            />
          </div>

          {isSetup && (
            <>
              <div>
                <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-slate-300" htmlFor="fullName">
                  Full Name
                </label>
                <input
                  id="fullName"
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Security Administrator"
                  className="w-full rounded-xl border border-sentinel-cyan/25 bg-navy-900/80 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-sentinel-cyan focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-slate-300" htmlFor="email">
                  Email (Optional)
                </label>
                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@organization.local"
                  className="w-full rounded-xl border border-sentinel-cyan/25 bg-navy-900/80 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-sentinel-cyan focus:outline-none"
                />
              </div>
            </>
          )}

          <div>
            <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-slate-300" htmlFor="password">
              Password {isSetup && <span className="text-slate-500">(min 10 characters)</span>}
            </label>
            <input
              id="password"
              type="password"
              required
              minLength={isSetup ? 10 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter secure passphrase"
              className="w-full rounded-xl border border-sentinel-cyan/25 bg-navy-900/80 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-sentinel-cyan focus:outline-none"
            />
          </div>

          {isSetup && (
            <div>
              <label
                className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-slate-300"
                htmlFor="confirmPassword"
              >
                Confirm Password
              </label>
              <input
                id="confirmPassword"
                type="password"
                required
                minLength={10}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter passphrase"
                className="w-full rounded-xl border border-sentinel-cyan/25 bg-navy-900/80 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-sentinel-cyan focus:outline-none"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-sentinel-blue to-sentinel-cyan px-4 py-2.5 font-display text-xs font-bold tracking-wider text-navy-950 transition hover:brightness-110 disabled:opacity-60"
          >
            {isSetup ? <UserPlus className="h-4 w-4" /> : <Lock className="h-4 w-4" />}
            <span>
              {submitting
                ? "AUTHENTICATING..."
                : isSetup
                  ? "Create Local Administrator"
                  : "Sign In to Console"}
            </span>
          </button>
        </form>

        <p className="mt-5 border-t border-white/10 pt-4 font-mono text-[10px] leading-relaxed text-slate-400">
          Zero-trust localhost architecture: credentials and telemetry stay local unless cloud connectors are explicitly authorized.
        </p>
      </div>
    </div>
  );
}
