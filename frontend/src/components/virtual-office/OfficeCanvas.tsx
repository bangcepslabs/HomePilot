import { useEffect, useRef } from "react";
import { Application, Container, Graphics, Sprite, Text, TextStyle, Texture } from "pixi.js";
import type { OfficeService } from "./model";
import { officeLayout } from "./model";

type Props = { services: OfficeService[]; theme: "light" | "dark"; zoom: number; reducedMotion: boolean; onReady: (ready: boolean) => void };
const colors: Record<string, number> = { IDLE: 0x69a98a, WORKING: 0x68a2df, SUCCESS: 0x62b995, WARNING: 0xe2a64c, ERROR: 0xe36c68, OFFLINE: 0x87909d, UNKNOWN: 0xa4a4ad };

function characterTexture(state: string) {
  const canvas = document.createElement("canvas"); canvas.width = 24; canvas.height = 32;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("2D canvas is unavailable");
  const color = `#${(colors[state] ?? colors.UNKNOWN ?? 0xa4a4ad).toString(16).padStart(6, "0")}`;
  context.imageSmoothingEnabled = false;
  context.fillStyle = "#5b3b32"; context.fillRect(7, 2, 10, 8);
  context.fillStyle = "#f1c5a3"; context.fillRect(8, 4, 8, 7);
  context.fillStyle = color; context.fillRect(5, 12, 14, 12);
  context.fillStyle = "#33404b"; context.fillRect(6, 24, 5, 7); context.fillRect(13, 24, 5, 7);
  context.fillStyle = "#fff"; context.fillRect(9, 7, 2, 2); context.fillRect(14, 7, 2, 2);
  const texture = Texture.from(canvas); texture.source.scaleMode = "nearest";
  return texture;
}
export default function OfficeCanvas({ services, theme, zoom, reducedMotion, onReady }: Props) {
  const mountRef = useRef<HTMLDivElement>(null);
  const appRef = useRef<Application | null>(null);
  const redrawRef = useRef<() => void>(() => undefined);
  const servicesRef = useRef(services);
  const themeRef = useRef(theme);
  const motionRef = useRef(reducedMotion);
  const zoomRef = useRef(zoom);
  const onReadyRef = useRef(onReady);

  useEffect(() => {
    servicesRef.current = services; themeRef.current = theme; motionRef.current = reducedMotion; zoomRef.current = zoom; onReadyRef.current = onReady;
    redrawRef.current();
  }, [services, theme, zoom, reducedMotion, onReady]);

  useEffect(() => {
    if (reducedMotion) { appRef.current?.stop(); appRef.current?.render(); }
    else if (document.visibilityState === "visible") appRef.current?.start();
  }, [reducedMotion]);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    let cancelled = false; let app: Application | undefined; let observer: IntersectionObserver | undefined;
    let textures: Texture[] = []; const scene = new Container(); let characters: Array<{ sprite: Sprite; index: number }> = []; let spriteHomeX = new Map<Sprite, number>();
    let startX = 0; let startY = 0; let dragX = 0; let dragY = 0; let pointerDown = false;
    let lastSignature = "";
    const onPointerDown = (event: PointerEvent) => { pointerDown = true; startX = event.clientX - dragX; startY = event.clientY - dragY; mount.setPointerCapture(event.pointerId); };
    const onPointerMove = (event: PointerEvent) => { if (!pointerDown) return; dragX = event.clientX - startX; dragY = event.clientY - startY; scene.x = dragX; scene.y = dragY; };
    const onPointerUp = () => { pointerDown = false; };
    mount.addEventListener("pointerdown", onPointerDown); mount.addEventListener("pointermove", onPointerMove); mount.addEventListener("pointerup", onPointerUp); mount.addEventListener("pointercancel", onPointerUp);

    const draw = () => {
      if (!app) return;
      const dark = themeRef.current === "dark";
      const signature = `${dark}|${servicesRef.current.map((item) => `${item.service.id}:${item.service.name}:${item.state}`).join("|")}`;
      if (signature === lastSignature) { scene.x = dragX; scene.y = dragY; scene.scale.set(zoomRef.current); app.render(); return; }
      lastSignature = signature;
      scene.removeChildren().forEach((child) => child.destroy({ children: true, texture: true, textureSource: true }));
      textures = []; characters = []; spriteHomeX = new Map();
      const floor = new Graphics();
      floor.rect(0, 0, 1020, Math.max(360, 188 + Math.ceil(servicesRef.current.length / 5) * 126)).fill(dark ? 0x252d37 : 0xece5d6);
      floor.rect(0, 0, 1020, 76).fill(dark ? 0x374653 : 0xb9c9c2);
      floor.rect(26, 18, 968, 16).fill(dark ? 0x1e2630 : 0xeee9dd);
      floor.rect(32, 52, 172, 15).fill(dark ? 0x1f2831 : 0xd8dfd8);
      floor.rect(824, 44, 156, 24).fill(dark ? 0x1d252e : 0xd5ddd8);
      floor.rect(46, 88, 170, 40).fill(dark ? 0x354654 : 0xa8bbb2);
      floor.rect(58, 94, 49, 24).fill(dark ? 0x203346 : 0x608b92);
      floor.rect(118, 94, 38, 24).fill(dark ? 0x203346 : 0x608b92);
      floor.rect(168, 94, 35, 24).fill(dark ? 0x203346 : 0x608b92);
      floor.rect(856, 85, 112, 47).fill(dark ? 0x18222b : 0x748084);
      floor.rect(864, 91, 96, 8).fill(dark ? 0x2b3740 : 0x515f63);
      floor.rect(864, 105, 96, 8).fill(dark ? 0x2b3740 : 0x515f63);
      floor.rect(864, 119, 96, 8).fill(dark ? 0x2b3740 : 0x515f63);
      floor.circle(951, 95, 2).fill(0x68c28a); floor.circle(951, 109, 2).fill(0xe1ad4d); floor.circle(951, 123, 2).fill(0x68c28a);
      scene.addChild(floor);
      const slots = officeLayout(servicesRef.current.length);
      servicesRef.current.forEach((item, index) => {
        const position = slots[index];
        if (!position) return;
        const furniture = new Graphics();
        furniture.rect(position.x - 37, position.y + 30, 88, 35).fill(dark ? 0x664d3d : 0x99735a);
        furniture.rect(position.x - 16, position.y + 65, 42, 9).fill(dark ? 0x3d4650 : 0x60737b);
        furniture.rect(position.x - 19, position.y + 6, 52, 31).fill(dark ? 0x33414e : 0x627b82);
        furniture.rect(position.x - 14, position.y + 11, 42, 21).fill(colors[item.state] ?? colors.UNKNOWN);
        furniture.rect(position.x - 6, position.y + 38, 28, 6).fill(dark ? 0x1c2229 : 0xddd4c4);
        scene.addChild(furniture);
        if (item.state !== "OFFLINE") {
          const texture = characterTexture(item.state); textures.push(texture);
          const sprite = new Sprite(texture); sprite.anchor.set(0.5, 1); sprite.x = position.x + 5; sprite.y = position.y + 38;
          scene.addChild(sprite); characters.push({ sprite, index }); spriteHomeX.set(sprite, sprite.x);
        }
        const label = new Text({ text: item.service.name.slice(0, 22), style: new TextStyle({ fontFamily: "system-ui", fontSize: 12, fill: dark ? 0xf2f4f6 : 0x283442, align: "center" }) });
        label.anchor.set(0.5, 0); label.x = position.x + 5; label.y = position.y + 68; scene.addChild(label);
        const state = new Text({ text: item.state, style: new TextStyle({ fontFamily: "system-ui", fontSize: 9, fill: dark ? 0xe4e8ec : 0x48515a }) });
        state.anchor.set(0.5, 0); state.x = position.x + 5; state.y = position.y + 84; scene.addChild(state);
      });
      app.stage.removeChildren(); app.stage.addChild(scene);
      scene.x = dragX; scene.y = dragY;
      scene.scale.set(zoomRef.current);
      app.render();
    };
    redrawRef.current = draw;

    void (async () => {
      try {
        const next = new Application();
        await next.init({ width: 1020, height: Math.max(360, 188 + Math.ceil(servicesRef.current.length / 5) * 126), background: themeRef.current === "dark" ? "#252d37" : "#ece5d6", antialias: false, autoDensity: true, resolution: 1, preference: "webgl", autoStart: false, sharedTicker: false });
        if (cancelled) { next.destroy(true); return; }
        app = next; appRef.current = next; mount.appendChild(next.canvas); draw();
        next.ticker.maxFPS = 30;
        const spriteBase = new Map<Sprite, number>();
        let lastFpsTime = 0;
        next.ticker.add((ticker) => {
          if (ticker.lastTime - lastFpsTime >= 1000) { mount.dataset.fps = String(Math.round(ticker.FPS)); lastFpsTime = ticker.lastTime; }
          if (motionRef.current) return;
          characters.forEach(({ sprite, index }) => {
            const base = spriteBase.get(sprite) ?? sprite.y;
            spriteBase.set(sprite, base);
            const state = servicesRef.current[index]?.state;
            sprite.y = base + (state === "IDLE" ? Math.sin(ticker.lastTime / 520 + index) * 1.2 : 0);
            sprite.x = (spriteHomeX.get(sprite) ?? sprite.x) + (state === "WORKING" ? Math.sin(ticker.lastTime / 110 + index) * 1.4 : 0);
          });
        });
        observer = new IntersectionObserver(([entry]) => { if (!app) return; if (entry?.isIntersecting && document.visibilityState === "visible" && !motionRef.current) app.start(); else app.stop(); });
        observer.observe(mount);
        const onVisibility = () => { if (!app) return; if (document.visibilityState === "visible" && !motionRef.current) app.start(); else app.stop(); };
        document.addEventListener("visibilitychange", onVisibility);
        mount.dataset.ready = "true"; onReadyRef.current(true);
        const cleanupVisibility = () => document.removeEventListener("visibilitychange", onVisibility);
        cleanupRef.current = cleanupVisibility;
      } catch {
        if (!cancelled) onReadyRef.current(false);
      }
    })();

    return () => { cancelled = true; cleanupRef.current(); observer?.disconnect(); app?.stop(); if (appRef.current === app) appRef.current = null; app?.destroy(true, { children: true, texture: true, textureSource: true }); mount.removeEventListener("pointerdown", onPointerDown); mount.removeEventListener("pointermove", onPointerMove); mount.removeEventListener("pointerup", onPointerUp); mount.removeEventListener("pointercancel", onPointerUp); };
  }, []);

  const cleanupRef = useRef<() => void>(() => undefined);

  return <div className="office-canvas-wrap"><div className="office-canvas" data-testid="office-canvas" ref={mountRef} role="img" aria-label={`2D 가상 사무실. 실제 등록된 서비스 ${services.length}개`} /></div>;
}
