import { useEffect, useRef } from "react";
import { Application, Container, Graphics, Sprite, Text, TextStyle, Texture } from "pixi.js";
import type { OfficeService } from "./model";
import { officeLayout } from "./model";
import type { CharacterPreference } from "./officePreferences";

type Props = { services: OfficeService[]; theme: "light" | "dark"; zoom: number; reducedMotion: boolean; selectedId?: string | null; onSelect?: (id: string) => void; characterPreferences?: Record<string, CharacterPreference>; decorations?: boolean; columns?: number; onReady: (ready: boolean) => void };
const stateColors: Record<string, number> = { IDLE: 0x5dbe8b, WORKING: 0x58a8ec, SUCCESS: 0x61c989, WARNING: 0xf2b84b, ERROR: 0xef6b68, OFFLINE: 0x858e9b, UNKNOWN: 0xb6a3db };
const palette = ["#478e88", "#5974c1", "#bc7758", "#805a9b", "#5286a6", "#b66b85", "#768e54", "#bf8a3c"];

function charTexture(state: string, index: number, id: string, preference?: CharacterPreference) {
  const canvas = document.createElement("canvas"); canvas.width = 40; canvas.height = 54;
  const ctx = canvas.getContext("2d"); if (!ctx) throw new Error("2D canvas is unavailable");
  ctx.imageSmoothingEnabled = false;
  const hash = [...id].reduce((value, char) => (value * 31 + char.charCodeAt(0)) >>> 0, 7);
  const coat = palette[preference?.palette ?? ((hash + index) % palette.length)] ?? palette[0]!;
  const hair = ["#352d38", "#604338", "#353f50", "#76523f"][hash % 4] ?? "#352d38";
  ctx.fillStyle = "#39404b"; ctx.fillRect(10, 44, 7, 9); ctx.fillRect(23, 44, 7, 9);
  ctx.fillStyle = "#d5b393"; ctx.fillRect(7, 46, 11, 4); ctx.fillRect(22, 46, 11, 4);
  ctx.fillStyle = coat; ctx.fillRect(6, 25, 28, 20); ctx.fillRect(2, 28, 6, 14); ctx.fillRect(32, 28, 6, 14);
  ctx.fillStyle = "#ebc6a4"; ctx.fillRect(10, 10, 20, 18);
  ctx.fillStyle = hair; ctx.fillRect(8, 7, 24, 10); ctx.fillRect(7, 13, 5, 8);
  ctx.fillStyle = "#fff4df"; ctx.fillRect(13, 17, 4, 3); ctx.fillRect(23, 17, 4, 3);
  ctx.fillStyle = "#39404b"; ctx.fillRect(15, 18, 2, 2); ctx.fillRect(24, 18, 2, 2);
  ctx.fillStyle = "#f1d69b"; ctx.fillRect(18, 22, 4, 2);
  ctx.fillStyle = "#e9e5dc"; ctx.fillRect(16, 30, 8, 10);
  ctx.fillStyle = `#${(stateColors[state] ?? stateColors.UNKNOWN!).toString(16).padStart(6, "0")}`; ctx.fillRect(17, 31, 6, 6);
  const role = preference?.role ?? ["operator", "engineer", "analyst", "archivist", "coordinator"][hash % 5];
  if (role === "engineer") { ctx.fillStyle = "#edbd57"; ctx.fillRect(7, 7, 26, 4); ctx.fillRect(9, 4, 4, 5); ctx.fillRect(27, 4, 4, 5); }
  if (role === "analyst") { ctx.fillStyle = "#d7eef3"; ctx.fillRect(10, 14, 7, 2); ctx.fillRect(23, 14, 7, 2); ctx.fillRect(18, 14, 4, 2); }
  if (role === "archivist") { ctx.fillStyle = "#f2d893"; ctx.fillRect(9, 8, 22, 3); }
  if (role === "coordinator") { ctx.fillStyle = "#e47a69"; ctx.fillRect(17, 28, 7, 5); }
  const texture = Texture.from(canvas); texture.source.scaleMode = "nearest"; return texture;
}

function panel(g: Graphics, x: number, y: number, w: number, h: number, color: number, edge = 0x283746) {
  g.rect(x + 4, y + 5, w, h).fill(0x263341); g.rect(x, y, w, h).fill(color); g.rect(x, y, w, 4).fill(edge);
}

function drawPlant(g: Graphics, x: number, y: number, scale = 1) {
  g.rect(x - 9 * scale, y + 7 * scale, 18 * scale, 10 * scale).fill(0x976b4c);
  g.rect(x - 7 * scale, y + 7 * scale, 14 * scale, 3 * scale).fill(0xc39261);
  for (let i = 0; i < 6; i++) {
    const dx = ((i * 13) % 19 - 9) * scale; const dy = (i % 3) * 3 * scale;
    g.ellipse(x + dx, y + dy, 6 * scale, 11 * scale).fill([0x4e9a69, 0x69ae73, 0x3e805e][i % 3]!);
    g.rect(x - 1 * scale, y + 1 * scale, 2 * scale, 8 * scale).fill(0x386a53);
  }
}

function drawRoom(g: Graphics, theme: "light" | "dark", width: number, height: number, decorations: boolean) {
  const dark = theme === "dark";
  g.rect(0, 0, width, height).fill(dark ? 0x29333f : 0xc8bfae);
  g.rect(0, 0, width, 315).fill(dark ? 0x34414d : 0xd5cebf);
  // Pixel tiled floor
  for (let y = 12; y < height; y += 32) for (let x = 0; x < width; x += 40) {
    const shift = (Math.floor(y / 32) % 2) * 20;
    g.rect(x + shift, y, 38, 30).fill(((x / 40 + y / 32) % 2 === 0) ? (dark ? 0x303c48 : 0xb9ad9d) : (dark ? 0x35424e : 0xc2b5a4));
    g.rect(x + shift, y + 29, 38, 2).fill(dark ? 0x28333e : 0xa49789);
  }
  // Outer wall, windows and warm trim
  g.rect(0, 0, width, 14).fill(dark ? 0x202b35 : 0x605c61); g.rect(0, 14, width, 5).fill(0xd2a56d);
  for (const x of [42, 388, 734]) {
    g.rect(x, 34, 178, 91).fill(dark ? 0x647d8a : 0x5d7f8b); g.rect(x + 7, 41, 164, 77).fill(dark ? 0xa1d4d4 : 0xb9dfd9);
    g.rect(x + 81, 41, 5, 77).fill(0x657d82); g.rect(x + 7, 76, 164, 5).fill(0x657d82);
    g.rect(x - 3, 31, 184, 6).fill(0xd0a576);
  }
  // General workspace rug and paired benches
  g.roundRect(32, 154, 304, 145, 8).fill(dark ? 0x3b4a58 : 0x62717a);
  g.roundRect(350, 154, 320, 145, 8).fill(dark ? 0x3b4a58 : 0x62717a);
  g.roundRect(684, 154, 304, 145, 8).fill(dark ? 0x3b4a58 : 0x62717a);
  for (const x of [62, 156, 250, 382, 476, 570, 720, 814, 908]) {
    panel(g, x, 183, 74, 35, dark ? 0xb9c5c9 : 0xd8d9d3, 0x4a525b);
    g.rect(x + 8, 188, 58, 23).fill([0x426a74, 0x527087, 0x4e7868][Math.floor(x / 90) % 3]!);
    g.rect(x + 12, 192, 24, 3).fill(0x85ced2); g.rect(x + 12, 198, 42, 2).fill(0xe0d48c);
    g.rect(x + 33, 218, 9, 7).fill(0x7c8790);
    g.roundRect(x + 20, 258, 35, 16, 4).fill(0x465461); g.rect(x + 23, 261, 29, 3).fill(0x71808b);
  }
  // Command center on the left
  panel(g, 36, 142, 210, 26, dark ? 0x536b78 : 0x8e9f9d); g.rect(46, 147, 190, 5).fill(0xd4b378);
  for (const x of [56, 114, 172]) { g.rect(x, 108, 42, 31).fill(0x35424f); g.rect(x + 4, 112, 34, 22).fill(0x5797a2); g.rect(x + 7, 116, 28, 3).fill(0x91d3ce); }
  if (decorations) drawPlant(g, 286, 123, 0.95);
  // AI lab in the middle
  panel(g, 374, 142, 271, 26, dark ? 0x536b78 : 0x8e9f9d); g.rect(385, 147, 249, 5).fill(0xb58161);
  g.rect(396, 87, 72, 48).fill(0x35404c); g.rect(402, 92, 60, 35).fill(0x7563a8); g.rect(409, 98, 19, 3).fill(0x85d5dd); g.rect(409, 105, 43, 3).fill(0xf1d58e);
  g.rect(486, 96, 53, 38).fill(0x455663); g.rect(491, 101, 43, 28).fill(0x2e7585); g.circle(512, 115, 7).fill(0x87d6c6);
  g.rect(556, 95, 60, 40).fill(0x424b58); g.rect(561, 100, 50, 29).fill(0x8c789e); g.rect(568, 106, 36, 3).fill(0xf3ca75);
  if (decorations) drawPlant(g, 620, 120, 0.75);
  // Server room racks at right, no Docker integration implied
  for (const x of [704, 774, 844, 914]) {
    panel(g, x, 78, 56, 75, dark ? 0x282d39 : 0x444752, 0x252c37);
    g.rect(x + 7, 89, 42, 4).fill(0x536172);
    for (let row = 0; row < 4; row++) {
      g.rect(x + 9, 98 + row * 11, 38, 7).fill(0x202934); g.rect(x + 14, 100 + row * 11, 20, 2).fill(0x667786);
      g.rect(x + 39, 100 + row * 11, 3, 3).fill(row % 3 ? 0x6fd38b : 0x43c5d6);
    }
  }
  // Meeting room along the base of shared area
  g.roundRect(690, 245, 267, 57, 8).fill(dark ? 0x48525e : 0x78848a);
  g.roundRect(742, 252, 165, 42, 14).fill(dark ? 0x9a7158 : 0xb8815d);
  g.rect(756, 260, 137, 5).fill(0xd2a176);
  for (const x of [720, 934]) for (const y of [252, 281]) g.roundRect(x, y, 18, 15, 5).fill(0x667d8b);
  // Lounge vignette at left lower edge
  g.roundRect(43, 245, 120, 57, 9).fill(dark ? 0x495563 : 0x82909a);
  g.roundRect(56, 252, 95, 30, 7).fill(0x528c9a); g.rect(62, 256, 82, 5).fill(0x79b7b4);
  g.circle(192, 274, 18).fill(0xc39261); g.circle(192, 268, 18).fill(0xdab778); if (decorations) drawPlant(g, 278, 273, 0.75);
  // Office desktop row frames, repeated workspaces below room zones
  for (let y = 326; y < height; y += 126) {
    g.rect(20, y - 12, width - 40, 3).fill(dark ? 0x43505c : 0x9b8d7e);
    if (decorations) for (let x = 28; x < width; x += 182) drawPlant(g, x + 86, y + 5, 0.32);
  }
}

export default function OfficeCanvas({ services, theme, zoom, reducedMotion, selectedId, onSelect, characterPreferences = {}, decorations = true, columns = 5, onReady }: Props) {
  const mountRef = useRef<HTMLDivElement>(null); const appRef = useRef<Application | null>(null); const redrawRef = useRef<() => void>(() => undefined);
  const servicesRef = useRef(services); const themeRef = useRef(theme); const motionRef = useRef(reducedMotion); const zoomRef = useRef(zoom); const selectedRef = useRef(selectedId); const selectRef = useRef(onSelect); const readyRef = useRef(onReady); const preferencesRef = useRef(characterPreferences); const decorationsRef = useRef(decorations); const columnsRef = useRef(columns);
  useEffect(() => { servicesRef.current = services; themeRef.current = theme; motionRef.current = reducedMotion; zoomRef.current = zoom; selectedRef.current = selectedId; selectRef.current = onSelect; readyRef.current = onReady; preferencesRef.current = characterPreferences; decorationsRef.current = decorations; columnsRef.current = columns; redrawRef.current(); }, [services, theme, zoom, reducedMotion, selectedId, onSelect, onReady, characterPreferences, decorations, columns]);
  useEffect(() => { if (reducedMotion) { appRef.current?.stop(); appRef.current?.render(); } else if (document.visibilityState === "visible") appRef.current?.start(); }, [reducedMotion]);
  useEffect(() => {
    const mount = mountRef.current; if (!mount) return;
    let cancelled = false; let app: Application | undefined; let observer: IntersectionObserver | undefined; let cleanupVisibility: () => void = () => undefined;
    let textures: Texture[] = []; const scene = new Container(); let characters: Array<{ sprite: Sprite; id: string; state: string; baseY: number; baseX: number; index: number }> = [];
    let dragX = 0; let dragY = 0; let pointerStart: { x: number; y: number; px: number; py: number } | null = null; let didDrag = false; let signature = "";
    const scale = () => app && mount.clientWidth ? app.canvas.width / mount.clientWidth : 1;
    const point = (event: PointerEvent) => ({ x: (event.clientX * scale() - scene.x) / scene.scale.x, y: (event.clientY * scale() - scene.y) / scene.scale.y });
    const down = (event: PointerEvent) => { pointerStart = { x: event.clientX, y: event.clientY, px: event.clientX * scale() - dragX, py: event.clientY * scale() - dragY }; didDrag = false; mount.setPointerCapture(event.pointerId); };
    const move = (event: PointerEvent) => { if (!pointerStart) return; if (Math.abs(event.clientX - pointerStart.x) + Math.abs(event.clientY - pointerStart.y) > 7) didDrag = true; if (!didDrag) return; dragX = event.clientX * scale() - pointerStart.px; dragY = event.clientY * scale() - pointerStart.py; scene.x = dragX; scene.y = dragY; };
    const up = (event: PointerEvent) => { if (pointerStart && !didDrag) { const p = point(event); const hit = [...characters].reverse().find((item) => Math.abs(p.x - item.sprite.x) < 30 && Math.abs(p.y - item.sprite.y + 24) < 35); if (hit) selectRef.current?.(hit.id); } pointerStart = null; };
    mount.addEventListener("pointerdown", down); mount.addEventListener("pointermove", move); mount.addEventListener("pointerup", up); mount.addEventListener("pointercancel", up);
    const draw = () => {
      if (!app) return;
      const list = servicesRef.current; const height = Math.max(470, 342 + Math.ceil(list.length / columnsRef.current) * 126); app.renderer.resize(1020, height);
      const nextSignature = `${themeRef.current}|${decorationsRef.current}|${list.map((item) => `${item.service.id}:${item.service.name}:${item.state}:${item.character?.recovery_status ?? ""}:${JSON.stringify(preferencesRef.current[item.service.id] ?? {})}`).join("/")}|${selectedRef.current ?? ""}`;
      if (nextSignature === signature) { scene.x = dragX; scene.y = dragY; scene.scale.set(zoomRef.current); app.render(); return; }
      signature = nextSignature; scene.removeChildren().forEach((child) => child.destroy({ children: true, texture: true, textureSource: true })); textures = []; characters = [];
      const background = new Graphics(); drawRoom(background, themeRef.current, 1020, height, decorationsRef.current); scene.addChild(background);
      const titleStyle = new TextStyle({ fontFamily: "system-ui", fontSize: 12, fill: themeRef.current === "dark" ? 0xe3ebee : 0x30434a, fontWeight: "700", letterSpacing: 1 });
      for (const [label, x, w] of [["COMMAND", 43, 210], ["AI LAB", 380, 248], ["SERVER ROOM", 704, 270], ["MEETING", 724, 190], ["LOUNGE", 58, 92]] as const) { const text = new Text({ text: label, style: titleStyle }); text.x = x; text.y = label === "MEETING" || label === "LOUNGE" ? 285 : 23; scene.addChild(text); if (w < 0) break; }
      const slots = officeLayout(list.length, columnsRef.current);
      list.forEach((item, index) => {
        const pos = slots[index]; if (!pos) return; const id = item.service.id; const c = new Graphics();
        // Desks, warm wood edge, monitor, keyboard and wheeled chair
        c.roundRect(pos.x - 58, pos.y + 24, 116, 49, 4).fill(0x6f5140); c.rect(pos.x - 56, pos.y + 25, 112, 7).fill(0xc29367); c.rect(pos.x - 51, pos.y + 71, 7, 22).fill(0x58636c); c.rect(pos.x + 44, pos.y + 71, 7, 22).fill(0x58636c);
        c.roundRect(pos.x - 30, pos.y - 8, 60, 34, 4).fill(0x35404c); c.rect(pos.x - 25, pos.y - 3, 50, 24).fill(stateColors[item.state] ?? stateColors.UNKNOWN!); c.rect(pos.x - 21, pos.y + 1, 42, 16).fill(themeRef.current === "dark" ? 0x162832 : 0x203f4b); c.rect(pos.x - 17, pos.y + 5, 25, 2).fill(0x79d0d3); c.rect(pos.x - 17, pos.y + 10, 35, 2).fill(0xe9d78b);
        c.roundRect(pos.x - 19, pos.y + 29, 38, 6, 2).fill(0xd8c9ab); c.rect(pos.x - 8, pos.y + 31, 17, 2).fill(0x667583);
        c.roundRect(pos.x - 24, pos.y + 76, 48, 20, 6).fill(0x394b5a); c.rect(pos.x - 20, pos.y + 80, 40, 4).fill(0x5b7180); c.rect(pos.x - 5, pos.y + 96, 10, 5).fill(0x6b737b); scene.addChild(c);
        const preference = preferencesRef.current[id];
        if (item.state !== "OFFLINE") { const texture = charTexture(item.state, index, id, preference); textures.push(texture); const sprite = new Sprite(texture); sprite.anchor.set(0.5, 1); sprite.x = pos.x; sprite.y = pos.y + 45; scene.addChild(sprite); characters.push({ sprite, id, state: item.state, baseY: sprite.y, baseX: sprite.x, index }); }
        if (selectedRef.current === id) { const ring = new Graphics(); ring.roundRect(pos.x - 61, pos.y - 13, 122, 120, 10).stroke({ color: 0xf0c56a, width: 3, alpha: 0.95 }); scene.addChild(ring); }
        const label = new Text({ text: (preference?.name || item.service.name).slice(0, 19), style: new TextStyle({ fontFamily: "system-ui", fontSize: 11, fill: themeRef.current === "dark" ? 0xf1f3f5 : 0x27313a, fontWeight: "600" }) }); label.anchor.set(0.5, 0); label.x = pos.x; label.y = pos.y + 105; scene.addChild(label);
        const status = new Text({ text: item.state, style: new TextStyle({ fontFamily: "system-ui", fontSize: 9, fill: stateColors[item.state] ?? stateColors.UNKNOWN! }) }); status.anchor.set(0.5, 0); status.x = pos.x; status.y = pos.y + 120; scene.addChild(status);
        if (preference?.bubble !== false && (item.state === "ERROR" || item.state === "WARNING" || item.state === "SUCCESS")) { const bubble = new Graphics(); bubble.roundRect(pos.x + 24, pos.y - 28, 27, 20, 7).fill(themeRef.current === "dark" ? 0x202b35 : 0xfff8e8); bubble.circle(pos.x + 32, pos.y - 18, 3).fill(stateColors[item.state] ?? stateColors.UNKNOWN!); const mark = new Text({ text: item.state === "ERROR" ? "!" : item.state === "SUCCESS" ? "✓" : "…", style: new TextStyle({ fontSize: 12, fill: 0x303640, fontWeight: "700" }) }); mark.x = pos.x + 37; mark.y = pos.y - 29; scene.addChild(bubble, mark); }
      });
      app.stage.removeChildren(); app.stage.addChild(scene); scene.x = dragX; scene.y = dragY; scene.scale.set(zoomRef.current); app.render();
    };
    redrawRef.current = draw;
    void (async () => { try {
      const next = new Application(); await next.init({ width: 1020, height: Math.max(470, 342 + Math.ceil(servicesRef.current.length / columnsRef.current) * 126), background: themeRef.current === "dark" ? "#29333f" : "#c8bfae", antialias: false, autoDensity: true, resolution: 1, preference: "webgl", autoStart: false, sharedTicker: false });
      if (cancelled) { next.destroy(true); return; } app = next; appRef.current = next; mount.appendChild(next.canvas); draw(); next.ticker.maxFPS = 30;
      const frameTimes: number[] = []; let lastPerformanceSample = 0;
      next.ticker.add((ticker) => {
        frameTimes.push(ticker.deltaMS); if (frameTimes.length > 120) frameTimes.shift();
        if (ticker.lastTime - lastPerformanceSample >= 1000 && frameTimes.length) {
          const sorted = [...frameTimes].sort((a, b) => a - b); const mean = sorted.reduce((total, frame) => total + frame, 0) / sorted.length;
          mount.dataset.fps = String(Math.round(ticker.FPS)); mount.dataset.frameMeanMs = mean.toFixed(2); mount.dataset.frameP95Ms = (sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1)] ?? 0).toFixed(2); mount.dataset.frameMaxMs = (sorted.at(-1) ?? 0).toFixed(2); lastPerformanceSample = ticker.lastTime;
        }
        if (motionRef.current) return;
        for (const item of characters) { if (preferencesRef.current[item.id]?.animation === false) continue; const phase = ticker.lastTime / 440 + item.index; item.sprite.y = item.baseY + (item.state === "IDLE" ? Math.sin(phase) * 1.4 : item.state === "SUCCESS" ? Math.max(0, Math.sin(phase * 1.5)) * -4 : 0); item.sprite.x = item.baseX + (item.state === "WORKING" ? Math.sin(phase * 2) * 1.4 : 0); }
      });
      observer = new IntersectionObserver(([entry]) => { if (!app) return; if (entry?.isIntersecting && document.visibilityState === "visible" && !motionRef.current) app.start(); else app.stop(); }); observer.observe(mount);
      const visibility = () => { if (document.visibilityState === "visible" && !motionRef.current) app?.start(); else app?.stop(); }; document.addEventListener("visibilitychange", visibility); cleanupVisibility = () => document.removeEventListener("visibilitychange", visibility);
      mount.dataset.ready = "true"; readyRef.current(true);
    } catch { if (!cancelled) readyRef.current(false); } })();
    return () => { cancelled = true; cleanupVisibility(); observer?.disconnect(); app?.stop(); if (appRef.current === app) appRef.current = null; app?.destroy(true, { children: true, texture: true, textureSource: true }); mount.removeEventListener("pointerdown", down); mount.removeEventListener("pointermove", move); mount.removeEventListener("pointerup", up); mount.removeEventListener("pointercancel", up); };
  }, []);
  const sceneHeight = Math.max(470, 342 + Math.ceil(services.length / columns) * 126);
  return <div className="office-canvas-wrap"><div className="office-canvas" data-testid="office-canvas" ref={mountRef} style={{ aspectRatio: `1020 / ${sceneHeight}` }} role="img" aria-label={`Virtual office with ${services.length} registered services`} /></div>;
}
