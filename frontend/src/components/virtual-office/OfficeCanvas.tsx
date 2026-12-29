import { useEffect, useRef } from "react";
import { Application, Container, Graphics, Sprite, Text, TextStyle, Texture } from "pixi.js";
import type { OfficeService } from "./model";
import { officeLayout } from "./model";
import { serviceRole } from "./model";

type Props = { services: OfficeService[]; theme: "light" | "dark"; zoom: number; reducedMotion: boolean; onReady: (ready: boolean) => void };
const colors: Record<string, number> = { IDLE: 0x69a98a, WORKING: 0x68a2df, SUCCESS: 0x62b995, WARNING: 0xe2a64c, ERROR: 0xe36c68, OFFLINE: 0x87909d, UNKNOWN: 0xa4a4ad };

function characterTexture(state: string, role: string) {
  const canvas = document.createElement("canvas"); canvas.width = 32; canvas.height = 44;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("2D canvas is unavailable");
  const outfit = role.includes("작가") ? "#5274c7" : role.includes("분석가") ? "#6858a7" : role.includes("사진") ? "#bb6c83" : role.includes("서버") ? "#388b83" : role.includes("관리자") ? "#3f75a6" : "#78869a";
  const stateColor = `#${(colors[state] ?? colors.UNKNOWN ?? 0xa4a4ad).toString(16).padStart(6, "0")}`;
  context.imageSmoothingEnabled = false;
  const hair = role.includes("사진") ? "#4f3c54" : role.includes("서버") ? "#303c4c" : role.includes("작가") ? "#704b37" : "#3b424b";
  context.fillStyle = "#25313b"; context.fillRect(8, 34, 6, 9); context.fillRect(19, 34, 6, 9);
  context.fillStyle = outfit; context.fillRect(5, 17, 22, 19);
  context.fillStyle = "#f1c5a3"; context.fillRect(8, 7, 16, 14);
  context.fillStyle = hair; context.fillRect(7, 4, 18, 7); context.fillRect(6, 8, 4, 8);
  context.fillStyle = "#fff"; context.fillRect(11, 12, 3, 3); context.fillRect(19, 12, 3, 3);
  context.fillStyle = "#25313b"; context.fillRect(12, 13, 1, 2); context.fillRect(20, 13, 1, 2);
  context.fillStyle = stateColor; context.fillRect(13, 20, 6, 6);
  context.fillStyle = "#e5ebf2"; context.fillRect(7, 26, 18, 2);
  if (role.includes("분석가")) { context.fillStyle = "#d7e5ff"; context.fillRect(9, 10, 6, 2); context.fillRect(18, 10, 6, 2); }
  if (role.includes("사진")) { context.fillStyle = "#e6c674"; context.fillRect(25, 21, 4, 8); }
  if (role.includes("서버")) { context.fillStyle = "#9fe0c8"; context.fillRect(24, 19, 3, 3); }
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
    const pointerScale = () => app && mount.clientWidth ? app.canvas.width / mount.clientWidth : 1;
    let lastSignature = "";
    const onPointerDown = (event: PointerEvent) => { pointerDown = true; const scale = pointerScale(); startX = event.clientX * scale - dragX; startY = event.clientY * scale - dragY; mount.setPointerCapture(event.pointerId); };
    const onPointerMove = (event: PointerEvent) => { if (!pointerDown) return; const scale = pointerScale(); dragX = event.clientX * scale - startX; dragY = event.clientY * scale - startY; scene.x = dragX; scene.y = dragY; };
    const onPointerUp = () => { pointerDown = false; };
    mount.addEventListener("pointerdown", onPointerDown); mount.addEventListener("pointermove", onPointerMove); mount.addEventListener("pointerup", onPointerUp); mount.addEventListener("pointercancel", onPointerUp);

    const draw = () => {
      if (!app) return;
      const dark = themeRef.current === "dark";
      const height = Math.max(430, 188 + Math.ceil(servicesRef.current.length / 5) * 126);
      app.renderer.resize(1020, height);
      const signature = `${dark}|${servicesRef.current.map((item) => `${item.service.id}:${item.service.name}:${item.state}`).join("|")}`;
      if (signature === lastSignature) { scene.x = dragX; scene.y = dragY; scene.scale.set(zoomRef.current); app.render(); return; }
      lastSignature = signature;
      scene.removeChildren().forEach((child) => child.destroy({ children: true, texture: true, textureSource: true }));
      textures = []; characters = []; spriteHomeX = new Map();
      const floor = new Graphics();
      floor.rect(0, 0, 1020, height).fill(dark ? 0x202b34 : 0xe9e4d8);
      floor.rect(0, 0, 1020, 84).fill(dark ? 0x344650 : 0x9fb8ad);
      floor.rect(24, 16, 972, 52).fill(dark ? 0x26343d : 0xe5e6d9);
      floor.rect(42, 25, 228, 34).fill(dark ? 0x20313b : 0x789da0);
      floor.rect(50, 31, 64, 22).fill(dark ? 0x668b91 : 0xaed0c8);
      floor.rect(122, 31, 64, 22).fill(dark ? 0x5d8088 : 0x95bcb7);
      floor.rect(194, 31, 64, 22).fill(dark ? 0x668b91 : 0xaed0c8);
      floor.rect(322, 22, 334, 43).fill(dark ? 0x293a43 : 0xd6ded6);
      floor.rect(344, 34, 292, 21).fill(dark ? 0x3e5660 : 0x9bb6ad);
      floor.rect(704, 20, 260, 48).fill(dark ? 0x26363f : 0xc5d0c7);
      floor.rect(718, 29, 232, 30).fill(dark ? 0x1e2e38 : 0x6e9294);
      floor.rect(0, 84, 1020, 5).fill(dark ? 0x17232a : 0xb6b3a8);
      for (let x = 0; x < 1020; x += 96) for (let y = 96; y < height; y += 80) floor.rect(x, y, 94, 78).fill((x / 96 + y / 80) % 2 ? (dark ? 0x26343d : 0xece8df) : (dark ? 0x293740 : 0xe7e2d7));
      floor.rect(38, 104, 174, 12).fill(dark ? 0x394c54 : 0xc2cdc3);
      floor.rect(48, 126, 146, 74).fill(dark ? 0x34434b : 0xabbcb1);
      floor.rect(60, 137, 122, 50).fill(dark ? 0x283740 : 0xd7ded1);
      floor.rect(67, 144, 108, 12).fill(dark ? 0x4b6670 : 0x729395);
      floor.rect(67, 164, 73, 8).fill(dark ? 0x4b6670 : 0x91aba2);
      floor.rect(815, 108, 154, 11).fill(dark ? 0x3b4c53 : 0xadb9ac);
      floor.rect(830, 126, 121, 68).fill(dark ? 0x2d3c43 : 0xb6c2b1);
      floor.rect(840, 137, 101, 46).fill(dark ? 0x3e5053 : 0xd9dfcf);
      floor.rect(846, 145, 89, 8).fill(dark ? 0x58736c : 0x829c82);
      floor.rect(846, 160, 64, 7).fill(dark ? 0x58736c : 0x9eae91);
      floor.rect(276, 111, 28, 74).fill(dark ? 0x58635f : 0x94765b);
      floor.rect(267, 178, 48, 18).fill(dark ? 0x435052 : 0x758378);
      floor.rect(272, 166, 38, 12).fill(dark ? 0x3c745f : 0x5d9872);
      floor.circle(279, 157, 17).fill(dark ? 0x48826b : 0x659b72);
      floor.circle(301, 154, 15).fill(dark ? 0x579375 : 0x79a881);
      scene.addChild(floor);
      const slots = officeLayout(servicesRef.current.length);
      servicesRef.current.forEach((item, index) => {
        const position = slots[index];
        if (!position) return;
        const furniture = new Graphics();
        furniture.roundRect(position.x - 48, position.y + 31, 104, 43, 5).fill(dark ? 0x654b3a : 0x987258);
        furniture.rect(position.x - 43, position.y + 35, 94, 5).fill(dark ? 0x795b44 : 0xb78d69);
        furniture.rect(position.x - 35, position.y + 70, 8, 25).fill(dark ? 0x344149 : 0x637778);
        furniture.rect(position.x + 34, position.y + 70, 8, 25).fill(dark ? 0x344149 : 0x637778);
        furniture.roundRect(position.x - 25, position.y + 1, 54, 35, 4).fill(dark ? 0x263941 : 0x4d686d);
        furniture.rect(position.x - 20, position.y + 6, 44, 24).fill(colors[item.state] ?? colors.UNKNOWN);
        furniture.rect(position.x - 16, position.y + 10, 36, 16).fill(dark ? 0x8ba9a4 : 0xd7e8d9);
        furniture.rect(position.x - 13, position.y + 13, 22, 2).fill(dark ? 0x377e83 : 0x4e8f88);
        furniture.rect(position.x - 13, position.y + 18, 29, 2).fill(dark ? 0x377e83 : 0x4e8f88);
        furniture.rect(position.x - 6, position.y + 37, 18, 3).fill(dark ? 0x1c2229 : 0xddd4c4);
        furniture.roundRect(position.x - 34, position.y + 66, 34, 22, 5).fill(dark ? 0x44505b : 0x81909a);
        furniture.rect(position.x - 30, position.y + 69, 26, 4).fill(dark ? 0x596875 : 0xaab5b5);
        scene.addChild(furniture);
        if (item.state !== "OFFLINE") {
          const texture = characterTexture(item.state, serviceRole(item.service)); textures.push(texture);
          const sprite = new Sprite(texture); sprite.anchor.set(0.5, 1); sprite.x = position.x + 3; sprite.y = position.y + 42;
          scene.addChild(sprite); characters.push({ sprite, index }); spriteHomeX.set(sprite, sprite.x);
        }
        const label = new Text({ text: item.service.name.slice(0, 22), style: new TextStyle({ fontFamily: "system-ui", fontSize: 12, fill: dark ? 0xf2f4f6 : 0x283442, align: "center", fontWeight: "600" }) });
        label.anchor.set(0.5, 0); label.x = position.x + 3; label.y = position.y + 99; scene.addChild(label);
        const state = new Text({ text: item.state, style: new TextStyle({ fontFamily: "system-ui", fontSize: 9, fill: colors[item.state] ?? colors.UNKNOWN }) });
        state.anchor.set(0.5, 0); state.x = position.x + 3; state.y = position.y + 116; scene.addChild(state);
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
        await next.init({ width: 1020, height: Math.max(430, 188 + Math.ceil(servicesRef.current.length / 5) * 126), background: themeRef.current === "dark" ? "#202b34" : "#e9e4d8", antialias: false, autoDensity: true, resolution: 1, preference: "webgl", autoStart: false, sharedTicker: false });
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

  const sceneHeight = Math.max(430, 188 + Math.ceil(services.length / 5) * 126);
  return <div className="office-canvas-wrap"><div className="office-canvas" data-testid="office-canvas" ref={mountRef} style={{ aspectRatio: `1020 / ${sceneHeight}` }} role="img" aria-label={`2D 가상 사무실. 실제 등록된 서비스 ${services.length}개`} /></div>;
}
