import { useState, type FormEvent } from "react";
import { Mic, Square } from "lucide-react";
import { useNavigate } from "react-router-dom";
import type { CoreStateKey } from "../lib/sentinelCoreState";
import type { DashboardOverview } from "../lib/types";

interface CommandConsoleProps {
  overview: DashboardOverview | null;
  ttsEnabled: boolean;
  onCoreStateChange: (state: CoreStateKey) => void;
  onTransmission: (text: string) => void;
}

interface SpeechRecognitionInstance {
  lang: string;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
}

export function CommandConsole({ overview, ttsEnabled, onCoreStateChange, onTransmission }: CommandConsoleProps) {
  const navigate = useNavigate();
  const [commandInput, setCommandInput] = useState("");
  const [transcript, setTranscript] = useState("Ready for command input.");
  const [speaking, setSpeaking] = useState(false);
  const [listening, setListening] = useState(false);

  function speakResponse(text: string) {
    setTranscript(text);
    onTransmission(text);
    if (!ttsEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) {
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.rate = 1.02;
      utter.pitch = 0.92;
      utter.onstart = () => setSpeaking(true);
      utter.onend = () => setSpeaking(false);
      utter.onerror = () => setSpeaking(false);
      window.speechSynthesis.speak(utter);
    } catch {
      setSpeaking(false);
    }
  }

  function stopSpeaking() {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }

  function processCommand(raw: string) {
    const cmd = raw.trim().toLowerCase();
    if (!cmd) return;
    onCoreStateChange("THINKING");

    window.setTimeout(() => {
      const threatsCount = overview?.detected_threats ?? 0;
      const pendingApprovals = overview?.pending_approvals ?? 0;
      const appsCount = overview?.total_applications ?? 0;
      const latency = overview?.average_latency_ms ?? 0;

      if (cmd.includes("hello") || cmd.includes("hi")) {
        onCoreStateChange("SPEAKING");
        speakResponse(
          `SENTINEL AI online. Tracking ${appsCount} registered applications and ${overview?.agent_status_summary.length ?? 5} core agents.`
        );
      } else if (cmd.includes("simulate") || (cmd.includes("threat") && cmd.includes("alert"))) {
        onCoreStateChange("THREAT_DETECTED");
        navigate("/threats");
        speakResponse("Crimson defense posture engaged. Opening Threat Detection Center.");
      } else if (cmd.includes("threat")) {
        onCoreStateChange(threatsCount > 0 ? "THREAT_DETECTED" : "ANALYZING");
        navigate("/threats");
        speakResponse(`Opening Threat Detection Center. ${threatsCount} recorded threat detection(s) in database.`);
      } else if (cmd.includes("audit") || cmd.includes("scan")) {
        onCoreStateChange("SCANNING");
        navigate("/audits");
        speakResponse("Security Audit Center ready. Select an authorized AI application to launch an audit.");
      } else if (cmd.includes("approval")) {
        onCoreStateChange("LISTENING");
        navigate("/approvals");
        speakResponse(`Opening Human Approval Center. ${pendingApprovals} pending action(s) awaiting review.`);
      } else if (cmd.includes("incident")) {
        onCoreStateChange("ANALYZING");
        navigate("/incidents");
        speakResponse(`Opening Incident Management. ${overview?.critical_incidents ?? 0} active critical incident(s).`);
      } else if (cmd.includes("report")) {
        onCoreStateChange("SUCCESS");
        navigate("/reports");
        speakResponse("Analytics & Reports module active for PDF and CSV export.");
      } else if (cmd.includes("agent")) {
        onCoreStateChange("ANALYZING");
        navigate("/agents");
        speakResponse("Displaying AI Agent Management console for all five autonomous agents.");
      } else if (cmd.includes("health") || cmd.includes("status")) {
        onCoreStateChange("SUCCESS");
        navigate("/");
        speakResponse(
          `System status nominal: ${appsCount} app(s), ${overview?.total_monitored_requests ?? 0} monitored requests, average latency ${latency} ms.`
        );
      } else {
        onCoreStateChange("SPEAKING");
        speakResponse(`Command acknowledged: "${raw}". Try "check system health", "show threats", "start audit", or "show approvals".`);
      }
    }, 180);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!commandInput.trim()) return;
    processCommand(commandInput);
    setCommandInput("");
  }

  function handleVoiceClick() {
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const SR = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SR) {
      onCoreStateChange("LISTENING");
      processCommand("Check system health");
      return;
    }

    try {
      const rec = new SR();
      rec.lang = "en-US";
      setListening(true);
      onCoreStateChange("LISTENING");
      rec.onresult = (ev) => {
        const text = ev.results[0][0].transcript;
        setCommandInput(text);
        processCommand(text);
      };
      rec.onend = () => setListening(false);
      rec.onerror = () => {
        setListening(false);
        setTranscript("Microphone unavailable; type a command in the console.");
      };
      rec.start();
    } catch {
      setListening(false);
    }
  }

  return (
    <footer className="glass-panel pointer-events-auto shrink-0 border-x-0 border-b-0 border-t border-sentinel-cyan/20 px-4 py-2.5">
      <div className="mx-auto flex max-w-7xl flex-col items-stretch gap-2.5 md:flex-row md:items-center">
        <div className="flex shrink-0 items-center gap-2.5">
          <div
            className={`${
              speaking || listening ? "" : "wave-paused"
            } flex h-7 items-center gap-1 rounded-lg border border-sentinel-cyan/25 bg-navy-900/80 px-2.5`}
          >
            <span className="wave-bar w-1 rounded-full bg-sentinel-cyan" style={{ animationDelay: "0s" }} />
            <span className="wave-bar w-1 rounded-full bg-sentinel-blue" style={{ animationDelay: "0.15s" }} />
            <span className="wave-bar w-1 rounded-full bg-sentinel-cyan" style={{ animationDelay: "0.3s" }} />
            <span className="wave-bar w-1 rounded-full bg-sentinel-emerald" style={{ animationDelay: "0.45s" }} />
            <span className="wave-bar w-1 rounded-full bg-sentinel-cyan" style={{ animationDelay: "0.2s" }} />
          </div>

          <button
            type="button"
            onClick={handleVoiceClick}
            title="Voice Command (Web Speech API)"
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-sentinel-cyan/40 bg-sentinel-cyan/15 text-sentinel-cyan transition hover:bg-sentinel-cyan/25"
          >
            <Mic className="h-4 w-4" />
          </button>

          {speaking && (
            <button
              type="button"
              onClick={stopSpeaking}
              title="Stop Speaking"
              className="flex h-9 items-center gap-1 rounded-xl border border-sentinel-crimson/50 bg-sentinel-crimson/20 px-2.5 font-mono text-[11px] text-sentinel-crimson transition hover:bg-sentinel-crimson/30"
            >
              <Square className="h-3 w-3" />
              <span>STOP</span>
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="flex flex-1 items-center gap-2">
          <div className="relative flex-1">
            <span className="absolute left-3 top-1/2 -translate-y-1/2 font-mono text-xs text-sentinel-cyan">&gt;_</span>
            <input
              type="text"
              value={commandInput}
              onChange={(e) => setCommandInput(e.target.value)}
              placeholder='Try: "Show recent threats", "Start security audit", "Show approvals", "Check system health"...'
              className="w-full rounded-xl border border-sentinel-cyan/25 bg-navy-900/80 py-2 pl-8 pr-4 font-mono text-xs text-white placeholder-slate-500 focus:border-sentinel-cyan focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-xl bg-gradient-to-r from-sentinel-blue to-sentinel-cyan px-4 py-2 font-display text-[11px] font-bold tracking-wider text-navy-950 transition hover:brightness-110"
          >
            EXECUTE
          </button>
        </form>

        <div className="hidden max-w-sm items-center gap-2 rounded-xl border border-white/10 bg-navy-900/70 px-3 py-1.5 lg:flex">
          <span className="shrink-0 font-mono text-[10px] text-sentinel-cyan">SENTINEL:</span>
          <span className="truncate text-[11px] text-slate-300">{transcript}</span>
        </div>
      </div>
    </footer>
  );
}
