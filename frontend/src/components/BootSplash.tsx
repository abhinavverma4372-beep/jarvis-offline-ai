import { useEffect, useState } from "react";

const BOOT_LINES = [
  "SYNAPTIC SMART HOME SERVICES... SYNCHRONIZED",
  "UNIVERSAL OS KEYWORD LISTENER... ARMED",
  "ANDROID ADB PHONE BRIDGE... ONLINE",
  "SPEECH AND AUDIO SYNTACTIC CORE... ONLINE",
  "LOADING HIGH-FREQUENCY NLP TOKENIZER... READY",
  "INITIALIZING MULTIMODAL CONTEXT STREAM... ACTIVE",
  "SYNCING LOCAL MEMORY VECTOR DATABASE... COMPILED",
];

interface BootSplashProps {
  onComplete: () => void;
}

export function BootSplash({ onComplete }: BootSplashProps) {
  const [visibleLines, setVisibleLines] = useState(1);
  const [progress, setProgress] = useState(8);
  const [fading, setFading] = useState(false);

  useEffect(() => {
    const start = performance.now();
    const totalMs = 2200;

    const timer = window.setInterval(() => {
      const elapsed = performance.now() - start;
      const pct = Math.min(100, Math.round((elapsed / totalMs) * 100));
      setProgress(pct);
      const count = Math.min(
        BOOT_LINES.length,
        Math.max(1, Math.ceil((elapsed / (totalMs * 0.85)) * BOOT_LINES.length))
      );
      setVisibleLines(count);

      if (elapsed >= totalMs) {
        window.clearInterval(timer);
        setFading(true);
        window.setTimeout(onComplete, 380);
      }
    }, 60);

    return () => window.clearInterval(timer);
  }, [onComplete]);

  return (
    <div className={`boot-splash ${fading ? "fade-out" : ""}`}>
      <div className="boot-grid-bg" />
      <div className="boot-card">
        <div className="boot-scan-beam" aria-hidden="true" />
        <span className="corner tl" />
        <span className="corner tr" />
        <span className="corner bl" />
        <span className="corner br" />

        <div className="boot-left">
          <div className="boot-title">J.A.R.V.I.S. OS V10.0</div>
          <div className="boot-subtitle">STARK NEURAL HUD · ACOUSTIC CUDA &amp; SPATIAL CORE</div>

          <div className="boot-log">
            {BOOT_LINES.slice(0, visibleLines).map((line, idx) => (
              <div key={line} className="boot-log-line" style={{ animationDelay: `${idx * 40}ms` }}>
                <span className="boot-dot">▸</span> {line}
              </div>
            ))}
          </div>

          <div className="boot-progress-wrap">
            <div className="boot-progress-bar" style={{ width: `${progress}%` }} />
          </div>
          <div className="boot-footer-row">
            <span>INITIALIZING CORE SYNAPSE... {progress}%</span>
            <button
              type="button"
              className="boot-skip-btn"
              onClick={() => {
                setFading(true);
                window.setTimeout(onComplete, 180);
              }}
            >
              SKIP
            </button>
          </div>
        </div>

        <div className="boot-right">
          <div className="holo-reticle">
            <div className="holo-ring outer" />
            <div className="holo-ring mid" />
            <div className="holo-ring inner" />
            <div className="holo-crosshair h" />
            <div className="holo-crosshair v" />
            <div className="holo-core-dot" />
          </div>
        </div>
      </div>
    </div>
  );
}
