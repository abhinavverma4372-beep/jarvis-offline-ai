// Procedural WebAudio synthesizer for Iron Man Stark Lab HUD & Barehands gestures

class JarvisAudioFx {
  private ctx: AudioContext | null = null;
  public enabled = true;

  private ensureCtx(): AudioContext | null {
    if (!this.enabled || typeof window === "undefined") return null;
    if (!this.ctx) {
      const AC =
        window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AC) return null;
      this.ctx = new AC();
    }
    if (this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  public tone(freq: number, dur = 0.08, gain = 0.06, type: OscillatorType = "sine", sweepTo = 0, delay = 0) {
    const ctx = this.ensureCtx();
    if (!ctx) return;
    try {
      const t0 = ctx.currentTime + delay;
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, t0);
      if (sweepTo > 0) {
        osc.frequency.exponentialRampToValueAtTime(sweepTo, t0 + dur);
      }
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(gain, t0 + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      osc.connect(g);
      g.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + dur + 0.02);
    } catch {
      /* ignore autoplay restriction */
    }
  }

  public playGrab() {
    this.tone(420, 0.07, 0.055, "sine", 680);
  }

  public playRelease() {
    this.tone(520, 0.06, 0.04, "triangle", 320);
  }

  public playBloom() {
    this.tone(360, 0.14, 0.05, "sine", 720, 0);
    this.tone(540, 0.14, 0.04, "triangle", 980, 0.04);
  }

  public playSnapPull() {
    this.tone(240, 0.11, 0.08, "sawtooth", 880, 0);
    this.tone(660, 0.16, 0.06, "sine", 1320, 0.05);
  }

  public playClapReset() {
    this.tone(880, 0.14, 0.06, "sine", 260, 0);
    this.tone(520, 0.18, 0.045, "triangle", 190, 0.04);
  }

  public playModeSwitch() {
    this.tone(580, 0.09, 0.05, "sine", 920);
  }

  public playRepulsorCharge() {
    this.tone(280, 0.32, 0.06, "sawtooth", 1450, 0);
    this.tone(520, 0.28, 0.045, "sine", 1980, 0.04);
  }

  public playRepulsorBlast() {
    this.tone(1120, 0.18, 0.11, "sawtooth", 140, 0);
    this.tone(680, 0.24, 0.09, "triangle", 75, 0.02);
    this.tone(220, 0.28, 0.08, "sine", 55, 0.04);
  }

  public playTargetLock() {
    this.tone(1180, 0.05, 0.045, "square", 1480, 0);
    this.tone(1480, 0.07, 0.045, "sine", 1960, 0.055);
  }

  public playHudBoot() {
    this.tone(320, 0.14, 0.045, "sine", 640, 0);
    this.tone(640, 0.16, 0.045, "triangle", 960, 0.08);
    this.tone(960, 0.22, 0.05, "sine", 1280, 0.16);
  }

  public playNodConfirm() {
    this.tone(660, 0.07, 0.05, "sine", 880, 0);
    this.tone(880, 0.09, 0.05, "sine", 1320, 0.07);
  }

  public playShakeCancel() {
    this.tone(420, 0.08, 0.05, "triangle", 260, 0);
    this.tone(280, 0.1, 0.045, "triangle", 180, 0.08);
  }
}

export const audioFx = new JarvisAudioFx();
