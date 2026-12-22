export interface SentinelClientOptions {
  appKey: string;
  endpoint?: string;
  redactPrompts?: boolean;
}

export interface SentinelEventInput {
  provider: string;
  model_name: string;
  status?: "success" | "error" | "timeout" | "blocked";
  status_code?: number;
  latency_ms?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  estimated_cost_usd?: number;
  error_code?: string;
  error_message?: string;
  prompt_text?: string;
  response_text?: string;
  trace_id?: string;
  metadata?: Record<string, unknown>;
}

export interface IngestResponse {
  ingested_count: number;
  event_ids: string[];
  application_id: string;
}

export class SentinelClient {
  private readonly appKey: string;
  private readonly endpoint: string;
  private readonly redactPrompts: boolean;

  constructor(options: SentinelClientOptions) {
    this.appKey = options.appKey;
    this.endpoint = (options.endpoint ?? "http://127.0.0.1:8765").replace(/\/$/, "");
    this.redactPrompts = options.redactPrompts ?? true;
  }

  private sanitize(event: SentinelEventInput): SentinelEventInput {
    if (!this.redactPrompts) {
      return event;
    }
    const { prompt_text: _p, response_text: _r, ...rest } = event;
    return rest;
  }

  async trackEvent(event: SentinelEventInput): Promise<IngestResponse> {
    const response = await fetch(`${this.endpoint}/api/v1/events/ingest`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Sentinel-App-Key": this.appKey
      },
      body: JSON.stringify(this.sanitize(event))
    });

    if (!response.ok) {
      const detail = await response.text();
      throw new Error(`SENTINEL AI ingest failed (${response.status}): ${detail}`);
    }
    return (await response.json()) as IngestResponse;
  }

  async traceCall<T>(
    params: {
      provider: string;
      model_name: string;
      prompt_text?: string;
      metadata?: Record<string, unknown>;
    },
    fn: () => Promise<T>
  ): Promise<T> {
    const start = performance.now();
    let status: "success" | "error" = "success";
    let errorMessage: string | undefined;

    try {
      return await fn();
    } catch (err) {
      status = "error";
      errorMessage = err instanceof Error ? err.message : String(err);
      throw err;
    } finally {
      const latencyMs = Math.round((performance.now() - start) * 100) / 100;
      await this.trackEvent({
        provider: params.provider,
        model_name: params.model_name,
        status,
        status_code: status === "success" ? 200 : 500,
        latency_ms: latencyMs,
        error_message: errorMessage,
        prompt_text: params.prompt_text,
        metadata: params.metadata ?? {}
      }).catch(() => undefined);
    }
  }
}
