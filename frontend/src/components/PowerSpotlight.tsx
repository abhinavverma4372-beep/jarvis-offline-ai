import { FormEvent, useEffect, useRef, useState } from "react";
import { Command, Send, X, Zap } from "lucide-react";

interface PowerSpotlightProps {
  open: boolean;
  onClose: () => void;
  onExecute: (cmd: string) => void;
}

const SLASH_PRESETS = [
  { label: "/unlock — Unlock Android Phone", cmd: "Unlock my phone" },
  { label: "/shorts — Activate Auto-Scrolling Shorts", cmd: "Activate auto scrolling" },
  { label: "/3d — Project 3D Iron Man Mark 85 Hologram", cmd: "Generate 3D model of Iron Man Mark 85" },
  { label: "/ring — Toggle Studio Ring Light", cmd: "Turn on ring light" },
  { label: "/pdf — Generate PDF on World War", cmd: "Generate PDF on World War" },
  { label: "/ppt — Generate PPT on Artificial Intelligence", cmd: "Generate PPT on Artificial Intelligence" },
  { label: "/workspace — Open Test Workspace", cmd: "Open test workspace" },
  { label: "/undo — Reverse Last Command", cmd: "Undo" },
];

export function PowerSpotlight({ open, onClose, onExecute }: PowerSpotlightProps) {
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      window.setTimeout(() => inputRef.current?.focus(), 30);
    }
  }, [open]);

  if (!open) return null;

  const filtered = query.trim().startsWith("/")
    ? SLASH_PRESETS.filter((p) => p.label.toLowerCase().includes(query.trim().toLowerCase()))
    : SLASH_PRESETS;

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    const match = SLASH_PRESETS.find((p) => p.label.toLowerCase().startsWith(query.trim().toLowerCase()));
    onExecute(match ? match.cmd : query.trim());
    onClose();
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="spotlight-card" onClick={(e) => e.stopPropagation()}>
        <div className="spotlight-meta mono">
          <span>STARK COMMAND PALETTE // NEURAL ROUTER</span>
          <span>CTRL+SPACE · ESC</span>
        </div>
        <form onSubmit={submit} className="spotlight-bar">
          <Command size={16} color="#ffb703" />
          <input
            ref={inputRef}
            className="home-cmd-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Power Jarvis (Ctrl+Space) — type / command, math, or any instruction..."
          />
          <button type="submit" className="btn-gold">
            <Send size={13} /> Run
          </button>
          <button type="button" className="icon-btn" onClick={onClose}>
            <X size={14} />
          </button>
        </form>

        <div className="spotlight-list">
          {filtered.map((item) => (
            <button
              key={item.label}
              type="button"
              className="spotlight-item"
              onClick={() => {
                onExecute(item.cmd);
                onClose();
              }}
            >
              <Zap size={13} color="#ffb703" />
              <span>{item.label}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
