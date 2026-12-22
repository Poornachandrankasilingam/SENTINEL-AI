import { invoke } from "@tauri-apps/api/core";
import type { BackendConnection } from "./types";

declare global {
  interface Window {
    __TAURI_INTERNALS__?: unknown;
  }
}

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && Boolean(window.__TAURI_INTERNALS__);
}

export async function getBackendConnection(): Promise<BackendConnection> {
  if (isTauriRuntime()) {
    return invoke<BackendConnection>("get_backend_connection");
  }

  const baseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "http://127.0.0.1:8765";
  const ipcToken = (import.meta.env.VITE_IPC_TOKEN as string | undefined) || null;
  let port = 8765;
  try {
    port = Number(new URL(baseUrl).port) || 8765;
  } catch {
    port = 8765;
  }

  return {
    base_url: baseUrl.replace(/\/$/, ""),
    ipc_token: ipcToken,
    port,
    mode: "standalone",
    status: "healthy",
    last_error: null
  };
}

export async function restartBackendSidecar(): Promise<BackendConnection> {
  if (isTauriRuntime()) {
    return invoke<BackendConnection>("restart_backend");
  }
  return getBackendConnection();
}
