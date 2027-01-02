import { useEffect, useRef } from "react";
import { Application, Assets, Container, Graphics, Rectangle, Sprite, Text, TextStyle, Texture } from "pixi.js";
const characterAtlasUrl = new URL("../../assets/office-characters-v1.png", import.meta.url).href;
const legacyWalkingCharacterAtlasUrl = new URL("../../assets/office-characters-legacy-walking-v1.webp", import.meta.url).href;
const uniqueCharacterAtlasUrl = new URL("../../assets/office-characters-unique-idle-v2.webp", import.meta.url).href;
const uniqueWorkingCharacterAtlasUrl = new URL("../../assets/office-characters-unique-working-v2.webp", import.meta.url).href;
const uniqueWorkingAlternateCharacterAtlasUrl = new URL("../../assets/office-characters-unique-working-alt-v1.webp", import.meta.url).href;
const legacyWorkingAlternateCharacterAtlasUrl = new URL("../../assets/office-characters-working-alt-legacy-v1.webp", import.meta.url).href;
const uniqueWalkingCharacterAtlasUrl = new URL("../../assets/office-characters-unique-walking-v2.webp", import.meta.url).href;
const uniqueWalkingAlternateCharacterAtlasUrl = new URL("../../assets/office-characters-unique-walking-alt-v1.webp", import.meta.url).href;
const dayBackdropUrl = new URL("../../assets/office-backdrop-pixel-day-v1.png", import.meta.url).href;
const nightBackdropUrl = new URL("../../assets/office-backdrop-pixel-night-v1.png", import.meta.url).href;
const loungeUrl = new URL("../../assets/office-lounge-v1.png", import.meta.url).href;
import type { OfficeService } from "./model";
import { ambientOfficeFrame, automaticCharacterAppearances, characterFacingScale, idleBreathingFrame, isOfficePosition, isOfficePositionAvailable, nextAmbientJoinAt, officeCanvasHeight, officeCharacterBlockers, officeCharacterIsAwayFromDesk, officeCollisionObstacles, officeLoungeObstacles, officeMeetingSeats, officeMovementSegmentAvailable, officeSceneHeight, planOfficeDepartureRoute, planOfficeReturnRoute, recoveryVisualState, resolveOfficeLayout, scheduleOfficeReturn, scheduleOfficeReturnBatch, shouldReturnToDesk, stateReturnFrame, statusSignalFrame, usesIdleAmbientMovement, walkingCharacterFrame, workingCharacterFrame, workingRoleFrame, type OfficeAmbientReservation, type OfficePosition, type OfficeReturnReservation, type RecoveryVisualState } from "./model";
import type { CharacterPreference } from "./officePreferences";

type Props = { services: OfficeService[]; theme: "light" | "dark"; zoom: number; pan: OfficePosition; reducedMotion: boolean; selectedId?: string | null; onSelect?: (id: string) => void; characterPreferences?: Record<string, CharacterPreference>; decorations?: boolean; columns?: number; positions?: Record<string, OfficePosition>; layoutEditing?: boolean; onPositionChange?: (id: string, position: OfficePosition) => void; onZoomChange?: (zoom: number) => void; onPanChange?: (pan: OfficePosition) => void; onReady: (ready: boolean) => void };
const stateColors: Record<string, number> = { IDLE: 0x5dbe8b, WORKING: 0x58a8ec, SUCCESS: 0x61c989, WARNING: 0xf2b84b, ERROR: 0xef6b68, OFFLINE: 0x858e9b, UNKNOWN: 0xb6a3db, STALE: 0xd0a5e3 };
const MAX_OFFICE_RENDER_PIXELS = 1_000_000;
function officeRenderResolution(height: number): number {
  return Math.min(1, Math.sqrt(MAX_OFFICE_RENDER_PIXELS / (1020 * height)));
}
function setPositionIfChanged(target: Container, x: number, y: number): void {
  if (target.x !== x) target.x = x;
  if (target.y !== y) target.y = y;
}
function setScaleIfChanged(target: Container, x: number, y: number): void {
  if (target.scale.x !== x || target.scale.y !== y) target.scale.set(x, y);
}
const recoveryCues: Record<RecoveryVisualState, { mark: string; color: number }> = {
  PENDING: { mark: "…", color: 0xf2b84b },
  RUNNING: { mark: "↻", color: 0x58a8ec },
  SUCCEEDED: { mark: "✓", color: 0x61c989 },
  FAILED: { mark: "!", color: 0xef6b68 },
  BLOCKED: { mark: "×", color: 0xef6b68 },
  UNKNOWN: { mark: "?", color: 0xb6a3db },
  SIMULATED: { mark: "◇", color: 0x858e9b },
};
function makeCharacterFrames(atlas: Texture): Texture[][] {
  const cellWidth = atlas.width / 6;
  const cellHeight = atlas.height / 3;
  return Array.from({ length: 3 }, (_, row) => Array.from({ length: 6 }, (_, column) => {
    const texture = new Texture({ source: atlas.source, frame: new Rectangle(column * cellWidth, row * cellHeight, cellWidth, cellHeight) });
    texture.source.scaleMode = "nearest";
    return texture;
  }));
}

function makeUniqueCharacterFrames(atlas: Texture): Texture[] {
  const cellWidth = atlas.width / 6;
  const cellHeight = atlas.height / 4;
  return Array.from({ length: 24 }, (_, index) => {
    const texture = new Texture({ source: atlas.source, frame: new Rectangle((index % 6) * cellWidth, Math.floor(index / 6) * cellHeight, cellWidth, cellHeight) });
    texture.source.scaleMode = "nearest";
    return texture;
  });
}

function makeLegacyWalkingCharacterFrames(atlas: Texture): Texture[] {
  const cellWidth = atlas.width / 6;
  const cellHeight = atlas.height / 2;
  return Array.from({ length: 12 }, (_, index) => {
    const texture = new Texture({ source: atlas.source, frame: new Rectangle((index % 6) * cellWidth, Math.floor(index / 6) * cellHeight, cellWidth, cellHeight) });
    texture.source.scaleMode = "nearest";
    return texture;
  });
}

function makeLegacyWorkingAlternateFrames(atlas: Texture): Texture[] {
  const cellWidth = atlas.width / 3;
  const cellHeight = atlas.height / 2;
  return Array.from({ length: 6 }, (_, index) => {
    const texture = new Texture({ source: atlas.source, frame: new Rectangle((index % 3) * cellWidth, Math.floor(index / 3) * cellHeight, cellWidth, cellHeight) });
    texture.source.scaleMode = "nearest";
    return texture;
  });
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

function drawRoom(g: Graphics, theme: "light" | "dark", width: number, height: number, decorations: boolean, decorationHeight = height) {
  const dark = theme === "dark";
  const floorStart = 190;
  const plank = dark ? [0x3b344d, 0x433852] : [0xb97749, 0xc28050];
  const seam = dark ? 0x302a40 : 0x955b3a;
  g.rect(0, floorStart, width, Math.max(0, height - floorStart)).fill(dark ? 0x342e43 : 0xb37147);
  for (let y = floorStart; y < height; y += 18) {
    g.rect(0, y, width, 16).fill(plank[Math.floor((y - floorStart) / 18) % plank.length]);
    const offset = Math.floor((y - floorStart) / 18) % 2 === 0 ? 0 : 64;
    for (let x = offset; x < width; x += 128) g.rect(x, y, 2, 16).fill(seam);
    g.rect(0, y + 16, width, 2).fill(seam);
  }
  if (decorations) {
    for (let y = floorStart + 32; y < decorationHeight; y += 180) {
      drawPlant(g, 68, y, 0.42);
      drawPlant(g, width - 68, y + 72, 0.42);
    }
  }
}

export default function OfficeCanvas({ services, theme, zoom, pan, reducedMotion, selectedId, onSelect, characterPreferences = {}, decorations = true, columns = 5, positions = {}, layoutEditing = false, onPositionChange, onZoomChange, onPanChange, onReady }: Props) {
  const { x: panX, y: panY } = pan;
  const mountRef = useRef<HTMLDivElement>(null); const appRef = useRef<Application | null>(null); const redrawRef = useRef<() => void>(() => undefined);
  const servicesRef = useRef(services); const themeRef = useRef(theme); const motionRef = useRef(reducedMotion); const editingRef = useRef(layoutEditing); const zoomRef = useRef(zoom); const panRef = useRef(pan); const savedPanRef = useRef(pan); const applyPanRef = useRef<(next: OfficePosition) => void>(() => undefined); const selectedRef = useRef(selectedId); const selectRef = useRef(onSelect); const positionChangeRef = useRef(onPositionChange); const zoomChangeRef = useRef(onZoomChange); const panChangeRef = useRef(onPanChange); const readyRef = useRef(onReady); const preferencesRef = useRef(characterPreferences); const positionsRef = useRef(positions); const decorationsRef = useRef(decorations); const columnsRef = useRef(columns);
  useEffect(() => { servicesRef.current = services; themeRef.current = theme; motionRef.current = reducedMotion; editingRef.current = layoutEditing; zoomRef.current = zoom; if (panX !== savedPanRef.current.x || panY !== savedPanRef.current.y) { panRef.current = pan; savedPanRef.current = pan; applyPanRef.current(pan); } selectedRef.current = selectedId; selectRef.current = onSelect; positionChangeRef.current = onPositionChange; zoomChangeRef.current = onZoomChange; panChangeRef.current = onPanChange; readyRef.current = onReady; preferencesRef.current = characterPreferences; positionsRef.current = positions; decorationsRef.current = decorations; columnsRef.current = columns; redrawRef.current(); }, [services, theme, zoom, pan, panX, panY, reducedMotion, selectedId, onSelect, onPositionChange, onZoomChange, onPanChange, onReady, characterPreferences, positions, decorations, columns, layoutEditing]);
  useEffect(() => { if (reducedMotion || layoutEditing) { appRef.current?.stop(); appRef.current?.render(); } else if (document.visibilityState === "visible") appRef.current?.start(); }, [reducedMotion, layoutEditing]);
  useEffect(() => {
    const mount = mountRef.current; if (!mount) return;
    let cancelled = false; let app: Application | undefined; let observer: IntersectionObserver | undefined; let cleanupVisibility: () => void = () => undefined; let cleanupContextLoss: () => void = () => undefined;
    const stateJourneys = new Map<string, { state: string; recoveryState: RecoveryVisualState | null; startedAt: number; ambientJoinAt: number; ambientAnimationEnabled: boolean; returnStartedAt: number; from: OfficePosition; current: OfficePosition; returnToDesk: boolean; returnRoute?: OfficePosition[]; ambientRoute?: OfficePosition[]; loungeRoute?: OfficePosition[] }>();
    let ambientEpoch: number | null = null;
    let characterFrames: Texture[][] = []; let legacyWalkingCharacterFrames: Texture[] = []; let legacyWorkingAlternateCharacterFrames: Texture[] = []; let uniqueCharacterFrames: Texture[] = []; let uniqueWorkingCharacterFrames: Texture[] = []; let uniqueWorkingAlternateCharacterFrames: Texture[] = []; let uniqueWalkingCharacterFrames: Texture[] = []; let uniqueWalkingAlternateCharacterFrames: Texture[] = []; let loungeTexture: Texture | null = null; const scene = new Container(); let characters: Array<{ sprite: Sprite; idleTexture?: Texture; workingTexture?: Texture; alternateWorkingTexture?: Texture; walkingTexture?: Texture; alternateWalkingTexture?: Texture; shadow?: Graphics; label?: Text; labelBackground?: Graphics; labelHomeText?: string; status?: Text; id: string; state: string; recoveryState: RecoveryVisualState | null; baseY: number; baseX: number; baseScaleX: number; baseScaleY: number; baseRotation: number; index: number }> = [];
    let dragX = panRef.current.x; let dragY = panRef.current.y; let currentSceneHeight = officeSceneHeight(servicesRef.current.length, columnsRef.current); let pointerStart: { x: number; y: number; px: number; py: number } | null = null; let didDrag = false; let movingCharacter: (typeof characters)[number] | null = null; let moveOffset = { x: 0, y: 0 }; let signature = ""; let layoutSignature: string | null = null; let layoutReplanCount = 0; let rendererResizeCount = 0; let drawCount = 0; let appliedTheme: string | null = null; let renderedHeight: number | null = null; let renderedRendererHeight: number | null = null; let renderedRendererResolution: number | null = null;
    applyPanRef.current = (next) => { dragX = next.x; dragY = next.y; scene.x = dragX; scene.y = dragY; app?.render(); };
    const activePointers = new Map<number, { x: number; y: number }>();
    let pinchStart: { distance: number; zoom: number; worldX: number; worldY: number } | null = null;
    const scale = () => app && mount.getBoundingClientRect().width ? app.canvas.width / mount.getBoundingClientRect().width : 1;
    const localPoint = (event: PointerEvent) => { const rect = mount.getBoundingClientRect(); const factor = scale(); return { x: (event.clientX - rect.left) * factor, y: (event.clientY - rect.top) * factor }; };
    const point = (event: PointerEvent) => { const local = localPoint(event); return { x: (local.x - scene.x) / scene.scale.x, y: (local.y - scene.y) / scene.scale.y }; };
    const down = (event: PointerEvent) => {
      const local = localPoint(event);
      activePointers.set(event.pointerId, local);
      mount.setPointerCapture(event.pointerId);
      if (activePointers.size >= 2) {
        const [first, second] = [...activePointers.values()];
        if (!first || !second) return;
        const midpoint = { x: (first.x + second.x) / 2, y: (first.y + second.y) / 2 };
        const distance = Math.hypot(second.x - first.x, second.y - first.y);
        pinchStart = { distance: Math.max(1, distance), zoom: zoomRef.current, worldX: (midpoint.x - dragX) / zoomRef.current, worldY: (midpoint.y - dragY) / zoomRef.current };
        pointerStart = null; movingCharacter = null; didDrag = true;
        return;
      }
      const p = point(event);
      pointerStart = { x: event.clientX, y: event.clientY, px: local.x - dragX, py: local.y - dragY };
      didDrag = false;
      movingCharacter = editingRef.current ? [...characters].reverse().find((item) => Math.abs(p.x - item.sprite.x) < 34 && Math.abs(p.y - item.sprite.y + 24) < 38) ?? null : null;
      if (movingCharacter) moveOffset = { x: p.x - movingCharacter.sprite.x, y: p.y - movingCharacter.sprite.y };
    };
    const move = (event: PointerEvent) => {
      if (activePointers.has(event.pointerId)) activePointers.set(event.pointerId, localPoint(event));
      if (pinchStart && activePointers.size >= 2) {
        const [first, second] = [...activePointers.values()];
        if (!first || !second) return;
        event.preventDefault();
        const midpoint = { x: (first.x + second.x) / 2, y: (first.y + second.y) / 2 };
        const distance = Math.hypot(second.x - first.x, second.y - first.y);
        const nextZoom = Math.max(0.65, Math.min(1.6, pinchStart.zoom * distance / pinchStart.distance));
        zoomRef.current = nextZoom;
        dragX = midpoint.x - pinchStart.worldX * nextZoom;
        dragY = midpoint.y - pinchStart.worldY * nextZoom;
        scene.scale.set(nextZoom); scene.x = dragX; scene.y = dragY;
        zoomChangeRef.current?.(nextZoom);
        app?.render();
        return;
      }
      if (!pointerStart) return;
      if (Math.abs(event.clientX - pointerStart.x) + Math.abs(event.clientY - pointerStart.y) > 7) didDrag = true;
      if (!didDrag) return;
      if (movingCharacter) {
        const p = point(event); const height = currentSceneHeight;
        const raw = { x: Math.round((p.x - moveOffset.x) / 14) * 14, y: Math.round((p.y - moveOffset.y) / 14) * 14 };
        const placement = { x: Math.max(64, Math.min(956, raw.x)), y: Math.max(360, Math.min(height - 48, raw.y - 45)) };
        const candidate = { x: placement.x, y: placement.y + 45 };
        const occupied = officeCharacterBlockers(movingCharacter.id, characters.map((item) => ({ id: item.id, position: { x: item.sprite.x, y: item.sprite.y } })));
        if (isOfficePosition(placement, height) && isOfficePositionAvailable(candidate, occupied, officeCollisionObstacles(height, decorationsRef.current))) {
          movingCharacter.baseX = candidate.x; movingCharacter.baseY = candidate.y; movingCharacter.sprite.x = candidate.x; movingCharacter.sprite.y = candidate.y;
          const journey = stateJourneys.get(movingCharacter.id);
          if (journey) journey.current = candidate;
        }
        return;
      }
      const local = localPoint(event); dragX = local.x - pointerStart.px; dragY = local.y - pointerStart.py; scene.x = dragX; scene.y = dragY;
    };
    const up = (event: PointerEvent) => {
      activePointers.delete(event.pointerId);
      if (pinchStart) { panChangeRef.current?.({ x: dragX, y: dragY }); pinchStart = null; pointerStart = null; movingCharacter = null; didDrag = false; return; }
      if (pointerStart && movingCharacter) { if (didDrag) positionChangeRef.current?.(movingCharacter.id, { x: movingCharacter.baseX, y: movingCharacter.baseY - 45 }); else selectRef.current?.(movingCharacter.id); }
      else if (pointerStart && didDrag) panChangeRef.current?.({ x: dragX, y: dragY });
      else if (pointerStart) { const p = point(event); const hit = [...characters].reverse().find((item) => Math.abs(p.x - item.sprite.x) < 30 && Math.abs(p.y - item.sprite.y + 24) < 35); if (hit) selectRef.current?.(hit.id); }
      pointerStart = null; movingCharacter = null; didDrag = false;
    };
    const keydown = (event: KeyboardEvent) => {
      if (!editingRef.current) return;
      const target = characters.find((item) => item.id === selectedRef.current);
      if (!target) return;
      const step = event.shiftKey ? 56 : 14;
      const delta = event.key === "ArrowLeft" ? { x: -step, y: 0 }
        : event.key === "ArrowRight" ? { x: step, y: 0 }
          : event.key === "ArrowUp" ? { x: 0, y: -step }
            : event.key === "ArrowDown" ? { x: 0, y: step }
              : null;
      if (!delta) return;
      event.preventDefault();
      const height = currentSceneHeight;
      const placement = {
        x: Math.max(64, Math.min(956, target.sprite.x + delta.x)),
        y: Math.max(360, Math.min(height - 48, target.sprite.y - 45 + delta.y)),
      };
      const candidate = { x: placement.x, y: placement.y + 45 };
      const occupied = officeCharacterBlockers(target.id, characters.map((item) => ({ id: item.id, position: { x: item.sprite.x, y: item.sprite.y } })));
      if (!isOfficePosition(placement, height) || !isOfficePositionAvailable(candidate, occupied, officeCollisionObstacles(height, decorationsRef.current))) return;
      target.baseX = candidate.x; target.baseY = candidate.y; target.sprite.x = candidate.x; target.sprite.y = candidate.y;
      const journey = stateJourneys.get(target.id);
      if (journey) journey.current = candidate;
      positionChangeRef.current?.(target.id, placement);
    };
    mount.addEventListener("pointerdown", down); mount.addEventListener("pointermove", move); mount.addEventListener("pointerup", up); mount.addEventListener("pointercancel", up);
    mount.addEventListener("keydown", keydown);
    const draw = () => {
      if (!app) return;
      if (import.meta.env.DEV) {
        drawCount += 1;
        mount.dataset.drawCount = String(drawCount);
      }
      const now = app.ticker.lastTime;
      if (ambientEpoch === null) ambientEpoch = now;
      const epoch = ambientEpoch;
      const list = servicesRef.current; const layout = resolveOfficeLayout(list.map((item) => item.service.id), positionsRef.current, columnsRef.current, decorationsRef.current); const height = layout.canvasHeight; currentSceneHeight = layout.height;
      const nextLayoutSignature = JSON.stringify({ serviceIds: list.map((item) => item.service.id), positions: layout.positions, height: layout.height, decorations: decorationsRef.current });
      const layoutChanged = layoutSignature !== null && layoutSignature !== nextLayoutSignature;
      if (layoutChanged) {
        if (import.meta.env.DEV) layoutReplanCount += 1;
      }
      layoutSignature = nextLayoutSignature;
      if (import.meta.env.DEV) mount.dataset.layoutReplanCount = String(layoutReplanCount);
      const initialJourneys = stateJourneys.size === 0;
      const dark = themeRef.current === "dark";
      const resolution = officeRenderResolution(height);
      if (renderedRendererHeight !== height || renderedRendererResolution !== resolution) {
        app.renderer.resize(1020, height, resolution);
        renderedRendererHeight = height;
        renderedRendererResolution = resolution;
        if (import.meta.env.DEV) {
          rendererResizeCount += 1;
          mount.dataset.rendererResizeCount = String(rendererResizeCount);
        }
      }
      if (import.meta.env.DEV) mount.dataset.rendererResolution = String(app.renderer.resolution);
      if (renderedHeight !== height) {
        mount.style.aspectRatio = `1020 / ${height}`;
        mount.dataset.sceneHeight = String(height);
        renderedHeight = height;
      }
      if (appliedTheme !== themeRef.current) {
        mount.style.backgroundImage = `url("${dark ? nightBackdropUrl : dayBackdropUrl}")`;
        mount.style.backgroundRepeat = "no-repeat"; mount.style.backgroundPosition = "top center"; mount.style.backgroundSize = "100% auto";
        mount.style.backgroundColor = dark ? "#29333f" : "#c8bfae";
        appliedTheme = themeRef.current;
      }
      const nextSignature = `${themeRef.current}|${decorationsRef.current}|${editingRef.current}|${JSON.stringify(positionsRef.current)}|${list.map((item) => `${item.service.id}:${item.service.name}:${item.state}:${item.character?.recovery_status ?? ""}:${JSON.stringify(preferencesRef.current[item.service.id] ?? {})}`).join("/")}|${selectedRef.current ?? ""}`;
      if (nextSignature === signature) { scene.x = dragX; scene.y = dragY; scene.scale.set(zoomRef.current); app.render(); return; }
      signature = nextSignature; scene.removeChildren().forEach((child) => child.destroy({ children: true, texture: false, textureSource: false })); characters = [];
      const background = new Graphics(); drawRoom(background, themeRef.current, 1020, height, decorationsRef.current, layout.height); background.cacheAsTexture(true); scene.addChild(background);
      if (loungeTexture) {
        const lounge = new Sprite(loungeTexture); lounge.x = 150; lounge.y = layout.height + 8; lounge.width = 720; lounge.height = 360; scene.addChild(lounge);
        const loungeTitle = new Text({ text: "LOUNGE · 장식 연출", style: new TextStyle({ fontFamily: "system-ui", fontSize: 12, fill: dark ? 0xe3ebee : 0x30434a, fontWeight: "700", letterSpacing: 1 }) }); loungeTitle.x = 444; loungeTitle.y = layout.height + 8; scene.addChild(loungeTitle);
      }
      const roomTitleLayer = new Container();
      const titleStyle = new TextStyle({ fontFamily: "system-ui", fontSize: 12, fill: 0xf5f7f8, fontWeight: "700", letterSpacing: 1 });
      for (const [label, x, width] of [["CONTROL", 46, 64], ["MEETING ROOM", 430, 111], ["SERVER ROOM", 800, 103]] as const) {
        const badge = new Graphics();
        badge.roundRect(x - 9, 17, width + 18, 24, 7).fill({ color: dark ? 0x111821 : 0x24313b, alpha: 0.96 });
        const text = new Text({ text: label, style: titleStyle }); text.x = x; text.y = 22;
        roomTitleLayer.addChild(badge, text);
      }
      // Batch unchanged desk furniture into one Graphics object. A cache texture
      // for every service would create avoidable draw and texture resources.
      const deskFurniture = new Graphics();
      const deskScreens = new Graphics();
      scene.addChild(deskFurniture, deskScreens);
      const slots = layout.positions;
      const desks = slots.map((slot) => ({ x: slot.x, y: slot.y + 45 }));
      const priorPositions = list.map((item, index) => {
        const previous = stateJourneys.get(item.service.id);
        const slot = slots[index];
        return previous?.current ?? { x: slot?.x ?? 0, y: (slot?.y ?? 0) + 45 };
      });
      const returnReservationsFor = (excludeIndex: number): OfficeReturnReservation[] => list.flatMap((other, otherIndex) => {
        if (otherIndex === excludeIndex) return [];
        const journey = stateJourneys.get(other.service.id);
        const otherSlot = slots[otherIndex];
        if (!journey?.returnToDesk || journey.returnRoute === undefined || journey.returnRoute.length < 2 || !otherSlot) return [];
        return [{ startAt: journey.returnStartedAt, from: journey.from, workstation: { x: otherSlot.x, y: otherSlot.y + 45 }, route: journey.returnRoute, durationMs: 1_300 }];
      });
      const meetingRouteFor = (index: number) => {
        const home = desks[index];
        const seat = officeMeetingSeats[index % officeMeetingSeats.length];
        if (!home || !seat) return [];
        const route = planOfficeDepartureRoute(home, seat, desks, officeCollisionObstacles(layout.height, decorationsRef.current), layout.height);
        return route ?? [];
      };
      const loungeRouteFor = (index: number) => {
        const home = desks[index];
        if (!home) return [];
        const target = { x: 510, y: layout.height + 342 };
        const obstacles = [...officeCollisionObstacles(layout.height, decorationsRef.current), ...officeLoungeObstacles(layout.height)];
        const route = planOfficeDepartureRoute(home, target, desks, obstacles, layout.canvasHeight);
        return route ?? [];
      };
      if (layoutChanged) {
        // Rebuild position-dependent routes without discarding confirmed state
        // transitions or the current sprite position. Replan all active returns
        // together so changed workstation destinations cannot make old, disjoint
        // routes overlap. Idle ambient movement waits for the planned returns.
        const returnObstacles = [
          ...officeCollisionObstacles(layout.height, decorationsRef.current),
          ...officeLoungeObstacles(layout.height),
        ];
        const routesToReplan = list.flatMap((item, index) => {
          const previous = stateJourneys.get(item.service.id);
          const home = desks[index];
          if (!previous || !home || previous.state !== item.state) return [];
          const awayFromDesk = Math.hypot(previous.current.x - home.x, previous.current.y - home.y) > 8;
          if (!previous.returnToDesk && !(previous.state === "IDLE" && awayFromDesk)) return [];
          const occupiedCharacterObstacles = priorPositions.flatMap((position, otherIndex) =>
            otherIndex !== index && list[otherIndex]?.state !== "OFFLINE"
              ? [{ ...position, halfWidth: 60, halfHeight: 64 }]
              : [],
          );
          const route = planOfficeReturnRoute(
            previous.current,
            home,
            desks,
            [...returnObstacles, ...occupiedCharacterObstacles],
            layout.canvasHeight,
          );
          return [{ index, from: previous.current, workstation: home, route }];
        });
        const replanIndices = new Set(routesToReplan.map(({ index }) => index));
        const existingReturns = list.flatMap((item, index) => {
          if (replanIndices.has(index)) return [];
          const journey = stateJourneys.get(item.service.id);
          const slot = slots[index];
          if (!journey?.returnToDesk || !journey.returnRoute || journey.returnRoute.length < 2 || !slot) return [];
          return [{ startAt: journey.returnStartedAt, from: journey.from, workstation: { x: slot.x, y: slot.y + 45 }, route: journey.returnRoute, durationMs: 1_300 }];
        });
        const schedulable = routesToReplan.filter((candidate) => (candidate.route?.length ?? 0) >= 2);
        const scheduled = scheduleOfficeReturnBatch(now, schedulable.map(({ from, workstation, route }) => ({
          from,
          workstation,
          route: route!,
          durationMs: 1_300,
        })), existingReturns);
        const scheduledByIndex = new Map(schedulable.map(({ index }, position) => [index, scheduled[position]]));
        list.forEach((item, index) => {
          const previous = stateJourneys.get(item.service.id);
          const home = desks[index];
          if (!previous || !home) return;
          const ambientRoute = item.state === "IDLE" ? meetingRouteFor(index) : undefined;
          const loungeRoute = item.state === "IDLE" ? loungeRouteFor(index) : undefined;
          const replan = routesToReplan.find((candidate) => candidate.index === index);
          if (replan) {
            const reservation = scheduledByIndex.get(index);
            stateJourneys.set(item.service.id, {
              ...previous,
              from: previous.current,
              returnStartedAt: reservation?.startAt ?? now,
              returnToDesk: true,
              returnRoute: reservation ? replan.route : [],
              ambientJoinAt: Number.POSITIVE_INFINITY,
              ambientRoute,
              loungeRoute,
            });
          } else {
            stateJourneys.set(item.service.id, {
              ...previous,
              ambientJoinAt: item.state === "IDLE" ? Number.POSITIVE_INFINITY : previous.ambientJoinAt,
              ambientRoute,
              loungeRoute,
            });
          }
        });
        const finalReturns = list.flatMap((item, index) => {
          const journey = stateJourneys.get(item.service.id);
          const slot = slots[index];
          if (!journey?.returnToDesk || !journey.returnRoute || journey.returnRoute.length < 2 || !slot) return [];
          return [{ startAt: journey.returnStartedAt, from: journey.from, workstation: { x: slot.x, y: slot.y + 45 }, route: journey.returnRoute, durationMs: 1_300 }];
        });
        list.forEach((item, index) => {
          if (item.state !== "IDLE") return;
          const journey = stateJourneys.get(item.service.id);
          const slot = slots[index];
          if (!journey || !slot || (journey.returnToDesk && (!journey.returnRoute || journey.returnRoute.length < 2))) return;
          journey.ambientJoinAt = nextAmbientJoinAt(now, epoch, {
            index,
            home: { x: slot.x, y: slot.y },
            serviceCount: list.length,
            decorations: decorationsRef.current,
            route: journey.ambientRoute,
            loungeRoute: journey.loungeRoute,
          }, finalReturns);
        });
      }
      const activeServiceIds = new Set(list.map((item) => item.service.id));
      for (const serviceId of stateJourneys.keys()) if (!activeServiceIds.has(serviceId)) stateJourneys.delete(serviceId);
      const automaticAppearances = automaticCharacterAppearances(list.map((item) => item.service.id));
      const appearanceIds = list.map((item) => {
        const palette = preferencesRef.current[item.service.id]?.palette;
        return palette !== undefined && palette >= 0 ? palette : automaticAppearances.get(item.service.id) ?? 0;
      });
      mount.dataset.appearanceCount = String(new Set(appearanceIds).size);
      mount.dataset.uniqueWorkingPoseCount = String(list.filter((item, index) => item.state === "WORKING" && appearanceIds[index]! >= 6).length);
      mount.dataset.workingAlternateAvailableCount = String(list.filter((item, index) => item.state === "WORKING" && (appearanceIds[index]! < 6 ? legacyWorkingAlternateCharacterFrames[appearanceIds[index]!] : uniqueWorkingAlternateCharacterFrames[appearanceIds[index]! - 6])).length);
      mount.dataset.uniqueWalkingPoseCount = String(list.filter((item, index) => {
        if (item.state !== "IDLE") return false;
        const identity = appearanceIds[index]!;
        return identity < 6 ? Boolean(legacyWalkingCharacterFrames[identity]) : Boolean(uniqueWalkingCharacterFrames[identity - 6]);
      }).length);
      mount.dataset.recoveryVisualCount = String(list.filter((item) => recoveryVisualState(item.character?.recovery_status) !== null).length);
      mount.dataset.recoveryRunningCount = String(list.filter((item) => recoveryVisualState(item.character?.recovery_status) === "RUNNING").length);
      list.forEach((item, index) => {
        const pos = slots[index]; if (!pos) return; const id = item.service.id; const home = { x: pos.x, y: pos.y + 45 }; const previousJourney = stateJourneys.get(id);
        const renderedPosition = previousJourney?.current ?? home;
        const currentRecoveryState = recoveryVisualState(item.character?.recovery_status);
        const ambientAnimationEnabled = preferencesRef.current[id]?.animation !== false;
        if (!previousJourney) {
          const ambientRoute = item.state === "IDLE" ? meetingRouteFor(index) : undefined;
          const loungeRoute = item.state === "IDLE" ? loungeRouteFor(index) : undefined;
          const activeReturns = item.state === "IDLE" ? returnReservationsFor(index) : [];
          const ambientJoinAt = item.state === "IDLE" && !initialJourneys
            ? nextAmbientJoinAt(now, epoch, { index, home: { x: pos.x, y: pos.y }, serviceCount: list.length, decorations: decorationsRef.current, route: ambientRoute, loungeRoute }, activeReturns)
            : epoch;
          stateJourneys.set(id, { state: item.state, recoveryState: currentRecoveryState, startedAt: now, ambientJoinAt, ambientAnimationEnabled, returnStartedAt: now, from: home, current: home, returnToDesk: false, ambientRoute, loungeRoute });
        }
        else if (previousJourney.state !== item.state || previousJourney.recoveryState !== currentRecoveryState) {
          const from = previousJourney.current;
          const returnToDesk = shouldReturnToDesk(item.state, currentRecoveryState, from, home);
          const occupiedCharacterObstacles = priorPositions.flatMap((position, otherIndex) =>
            otherIndex !== index && list[otherIndex]?.state !== "OFFLINE"
              ? [{ ...position, halfWidth: 60, halfHeight: 64 }]
              : [],
          );
          const returnObstacles = [
            ...officeCollisionObstacles(layout.height, decorationsRef.current),
            ...officeLoungeObstacles(layout.height),
            ...occupiedCharacterObstacles,
          ];
          const plannedReturn = returnToDesk ? planOfficeReturnRoute(from, home, desks, returnObstacles, layout.canvasHeight) : undefined;
          const returnReservations = returnReservationsFor(index);
          const ambientReservations: OfficeAmbientReservation[] = list.flatMap((other, otherIndex) => {
            if (otherIndex === index || other.state !== "IDLE" || preferencesRef.current[other.service.id]?.animation === false) return [];
            const journey = stateJourneys.get(other.service.id);
            const otherSlot = slots[otherIndex];
            if (!journey || !otherSlot) return [];
            return [{
              index: otherIndex,
              home: { x: otherSlot.x, y: otherSlot.y },
              serviceCount: list.length,
              elapsedAtRequest: now - epoch,
              joinDelayMs: Math.max(0, journey.ambientJoinAt - now),
              decorations: decorationsRef.current,
              route: journey.ambientRoute,
              loungeRoute: journey.loungeRoute,
            }];
          });
          const scheduledReturnAt = returnToDesk && plannedReturn?.length
            ? scheduleOfficeReturn(now, { from, workstation: home, route: plannedReturn, durationMs: 1_300 }, returnReservations, ambientReservations)
            : undefined;
          const returnRoute = returnToDesk && plannedReturn?.length && scheduledReturnAt !== undefined
            ? plannedReturn
            : returnToDesk ? [] : undefined;
          const returnStartedAt = scheduledReturnAt ?? now;
          const ambientRoute = item.state === "IDLE" ? meetingRouteFor(index) : undefined;
          const loungeRoute = item.state === "IDLE" ? loungeRouteFor(index) : undefined;
          const ambientJoinAt = item.state === "IDLE"
            ? nextAmbientJoinAt(now, epoch, { index, home: { x: pos.x, y: pos.y }, serviceCount: list.length, decorations: decorationsRef.current, route: ambientRoute, loungeRoute }, returnReservations)
            : previousJourney.ambientJoinAt;
          stateJourneys.set(id, { state: item.state, recoveryState: currentRecoveryState, startedAt: now, ambientJoinAt, ambientAnimationEnabled, returnStartedAt, from, current: from, returnToDesk, returnRoute, ambientRoute, loungeRoute });
        } else if (previousJourney.ambientAnimationEnabled !== ambientAnimationEnabled) {
          previousJourney.ambientAnimationEnabled = ambientAnimationEnabled;
          previousJourney.ambientJoinAt = item.state === "IDLE" && ambientAnimationEnabled
            ? nextAmbientJoinAt(now, epoch, {
              index,
              home: { x: pos.x, y: pos.y },
              serviceCount: list.length,
              decorations: decorationsRef.current,
              route: previousJourney.ambientRoute,
              loungeRoute: previousJourney.loungeRoute,
            }, returnReservationsFor(index))
            : item.state === "IDLE" ? Number.POSITIVE_INFINITY : previousJourney.ambientJoinAt;
        }
        // Desks, warm wood edge, monitor, keyboard and wheeled chair
        deskFurniture.roundRect(pos.x - 58, pos.y + 24, 116, 49, 4).fill(0x6f5140); deskFurniture.rect(pos.x - 56, pos.y + 25, 112, 7).fill(0xc29367); deskFurniture.rect(pos.x - 51, pos.y + 71, 7, 22).fill(0x58636c); deskFurniture.rect(pos.x + 44, pos.y + 71, 7, 22).fill(0x58636c);
        deskFurniture.roundRect(pos.x - 30, pos.y - 8, 60, 34, 4).fill(0x35404c); deskScreens.rect(pos.x - 25, pos.y - 3, 50, 24).fill(stateColors[item.state] ?? stateColors.UNKNOWN!); deskScreens.rect(pos.x - 21, pos.y + 1, 42, 16).fill(themeRef.current === "dark" ? 0x162832 : 0x203f4b); deskScreens.rect(pos.x - 17, pos.y + 5, 25, 2).fill(0x79d0d3); deskScreens.rect(pos.x - 17, pos.y + 10, 35, 2).fill(0xe9d78b);
        deskFurniture.roundRect(pos.x - 19, pos.y + 29, 38, 6, 2).fill(0xd8c9ab); deskFurniture.rect(pos.x - 8, pos.y + 31, 17, 2).fill(0x667583);
        deskFurniture.roundRect(pos.x - 24, pos.y + 76, 48, 20, 6).fill(0x394b5a); deskFurniture.rect(pos.x - 20, pos.y + 80, 40, 4).fill(0x5b7180); deskFurniture.rect(pos.x - 5, pos.y + 96, 10, 5).fill(0x6b737b);
        const preference = preferencesRef.current[id];
        const recoveryState = currentRecoveryState;
        const recoveryIsRunning = recoveryState === "RUNNING";
        let canvasCharacter: (typeof characters)[number] | undefined;
        if ((item.state !== "OFFLINE" || recoveryState !== null) && characterFrames.length) {
          const identity = preference && preference.palette >= 0 ? preference.palette : automaticAppearances.get(id) ?? 0;
          const pose = item.state === "WORKING" || recoveryIsRunning ? 1 : item.state === "WARNING" || item.state === "ERROR" ? 2 : 0;
          const texture = identity < 6
            ? characterFrames[pose]?.[identity]
            : item.state === "WORKING" || recoveryIsRunning
              ? uniqueWorkingCharacterFrames[identity - 6]
              : uniqueCharacterFrames[identity - 6];
          if (texture) {
            const sprite = new Sprite(texture); sprite.anchor.set(0.5, 1); sprite.width = 60; sprite.height = 60; sprite.x = renderedPosition.x; sprite.y = renderedPosition.y;
            const workingTexture = identity < 6 ? characterFrames[1]?.[identity] : uniqueWorkingCharacterFrames[identity - 6];
            const alternateWorkingTexture = identity < 6 ? legacyWorkingAlternateCharacterFrames[identity] : uniqueWorkingAlternateCharacterFrames[identity - 6];
            const walkingTexture = identity < 6 ? legacyWalkingCharacterFrames[identity] : uniqueWalkingCharacterFrames[identity - 6];
            const alternateWalkingTexture = identity < 6 ? legacyWalkingCharacterFrames[identity + 6] : uniqueWalkingAlternateCharacterFrames[identity - 6];
            const shadow = new Graphics(); shadow.ellipse(0, 0, 15, 3).fill({ color: 0x19232c, alpha: 0.28 }); shadow.x = renderedPosition.x; shadow.y = renderedPosition.y; scene.addChild(shadow, sprite);
            characters.push({ sprite, idleTexture: texture, workingTexture, alternateWorkingTexture, walkingTexture, alternateWalkingTexture, shadow, id, state: item.state, recoveryState, baseY: home.y, baseX: home.x, baseScaleX: sprite.scale.x, baseScaleY: sprite.scale.y, baseRotation: sprite.rotation, index });
            canvasCharacter = characters.at(-1);
          }
        } else if (item.state === "OFFLINE" && editingRef.current) {
          const dragTarget = new Sprite(Texture.WHITE); dragTarget.alpha = 0; dragTarget.anchor.set(0.5, 1); dragTarget.width = 60; dragTarget.height = 60; dragTarget.x = renderedPosition.x; dragTarget.y = renderedPosition.y;
          characters.push({ sprite: dragTarget, id, state: item.state, recoveryState: null, baseY: home.y, baseX: home.x, baseScaleX: dragTarget.scale.x, baseScaleY: dragTarget.scale.y, baseRotation: dragTarget.rotation, index });
          canvasCharacter = characters.at(-1);
        }
        if (selectedRef.current === id) { const ring = new Graphics(); ring.roundRect(renderedPosition.x - 61, renderedPosition.y - 58, 122, 120, 10).stroke({ color: 0xf0c56a, width: 3, alpha: 0.95 }); scene.addChild(ring); }
        const labelOutline = themeRef.current === "dark" ? 0x18212b : 0xfff7e7;
        const label = new Text({ text: (preference?.name || item.service.name).slice(0, 19), style: new TextStyle({ fontFamily: "system-ui", fontSize: 12, fill: 0xf5f7f8, fontWeight: "700", stroke: { color: 0x17212a, width: 2 }, dropShadow: { color: 0x111820, alpha: 0.7, angle: Math.PI / 4, blur: 1, distance: 1 } }) }); label.anchor.set(0.5, 0); label.x = renderedPosition.x; label.y = renderedPosition.y + 60;
        const displayedState = item.service.health_state === "STALE" ? "STALE" : item.state;
        const status = new Text({ text: displayedState, style: new TextStyle({ fontFamily: "system-ui", fontSize: 10, fill: stateColors[displayedState] ?? stateColors.UNKNOWN!, fontWeight: "700", stroke: { color: labelOutline, width: 2 }, dropShadow: { color: 0x111820, alpha: 0.7, angle: Math.PI / 4, blur: 1, distance: 1 } }) }); status.anchor.set(0.5, 0); status.x = renderedPosition.x; status.y = renderedPosition.y + 75; scene.addChild(status);
        const labelBackground = new Graphics();
        const labelWidth = Math.max(label.width, status.width) + 14;
        const labelHeight = label.height + status.height + 11;
        labelBackground.roundRect(-labelWidth / 2, -3, labelWidth, labelHeight, 5).fill({ color: 0x17212a, alpha: 0.88 });
        labelBackground.x = renderedPosition.x; labelBackground.y = renderedPosition.y + 60;
        scene.addChild(labelBackground, label, status);
        if (canvasCharacter) { canvasCharacter.label = label; canvasCharacter.labelBackground = labelBackground; canvasCharacter.labelHomeText = label.text; canvasCharacter.status = status; }
        const recoveryCue = recoveryState ? recoveryCues[recoveryState] : undefined;
        const hasStateBubble = item.state === "ERROR" || item.state === "WARNING" || item.state === "SUCCESS";
        if (preference?.bubble !== false && (recoveryCue || hasStateBubble)) {
          const bubble = new Graphics();
          bubble.roundRect(renderedPosition.x + 24, renderedPosition.y - 73, 27, 20, 7).fill(themeRef.current === "dark" ? 0x202b35 : 0xfff8e8);
          bubble.circle(renderedPosition.x + 32, renderedPosition.y - 63, 3).fill(recoveryCue?.color ?? stateColors[item.state] ?? stateColors.UNKNOWN!);
          const text = recoveryCue?.mark ?? (item.state === "ERROR" ? "!" : item.state === "SUCCESS" ? "✓" : "…");
          const mark = new Text({ text, style: new TextStyle({ fontSize: 12, fill: 0x303640, fontWeight: "700" }) });
          mark.x = renderedPosition.x + 37; mark.y = renderedPosition.y - 74; scene.addChild(bubble, mark);
        }
      });
      if (import.meta.env.DEV) mount.dataset.characterPositions = JSON.stringify(characters.map(({ id, sprite }) => ({ id, x: sprite.x, y: sprite.y })));
      scene.removeChild(roomTitleLayer); scene.addChild(roomTitleLayer);
      app.stage.removeChildren(); app.stage.addChild(scene); scene.x = dragX; scene.y = dragY; scene.scale.set(zoomRef.current); app.render();
    };
    redrawRef.current = draw;
    void (async () => { try {
      const [atlas, legacyWalkingAtlas, legacyWorkingAlternateAtlas, uniqueAtlas, uniqueWorkingAtlas, uniqueWorkingAlternateAtlas, uniqueWalkingAtlas, uniqueWalkingAlternateAtlas, loadedLounge] = await Promise.all([Assets.load<Texture>(characterAtlasUrl), Assets.load<Texture>(legacyWalkingCharacterAtlasUrl).catch(() => null), Assets.load<Texture>(legacyWorkingAlternateCharacterAtlasUrl).catch(() => null), Assets.load<Texture>(uniqueCharacterAtlasUrl), Assets.load<Texture>(uniqueWorkingCharacterAtlasUrl), Assets.load<Texture>(uniqueWorkingAlternateCharacterAtlasUrl).catch(() => null), Assets.load<Texture>(uniqueWalkingCharacterAtlasUrl).catch(() => null), Assets.load<Texture>(uniqueWalkingAlternateCharacterAtlasUrl).catch(() => null), Assets.load<Texture>(loungeUrl).catch(() => null)]);
      loungeTexture = loadedLounge;
      characterFrames = makeCharacterFrames(atlas);
      legacyWalkingCharacterFrames = legacyWalkingAtlas ? makeLegacyWalkingCharacterFrames(legacyWalkingAtlas) : [];
      legacyWorkingAlternateCharacterFrames = legacyWorkingAlternateAtlas ? makeLegacyWorkingAlternateFrames(legacyWorkingAlternateAtlas) : [];
      uniqueCharacterFrames = makeUniqueCharacterFrames(uniqueAtlas);
      uniqueWorkingCharacterFrames = makeUniqueCharacterFrames(uniqueWorkingAtlas);
      uniqueWorkingAlternateCharacterFrames = uniqueWorkingAlternateAtlas ? makeUniqueCharacterFrames(uniqueWorkingAlternateAtlas) : [];
      uniqueWalkingCharacterFrames = uniqueWalkingAtlas ? makeUniqueCharacterFrames(uniqueWalkingAtlas) : [];
      uniqueWalkingAlternateCharacterFrames = uniqueWalkingAlternateAtlas ? makeUniqueCharacterFrames(uniqueWalkingAlternateAtlas) : [];
      if (cancelled) { characterFrames.flat().forEach((texture) => texture.destroy(false)); legacyWalkingCharacterFrames.forEach((texture) => texture.destroy(false)); legacyWorkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWorkingCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWorkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWalkingCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWalkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); characterFrames = []; legacyWalkingCharacterFrames = []; legacyWorkingAlternateCharacterFrames = []; uniqueCharacterFrames = []; uniqueWorkingCharacterFrames = []; uniqueWorkingAlternateCharacterFrames = []; uniqueWalkingCharacterFrames = []; uniqueWalkingAlternateCharacterFrames = []; return; }
      const next = new Application();
      const initialHeight = officeCanvasHeight(servicesRef.current.length, columnsRef.current);
      const initialResolution = officeRenderResolution(initialHeight);
      await next.init({ width: 1020, height: initialHeight, backgroundAlpha: 0, antialias: false, autoDensity: true, resolution: initialResolution, preference: "webgl", autoStart: false, sharedTicker: false });
      if (cancelled) { next.destroy(true); characterFrames.flat().forEach((texture) => texture.destroy(false)); legacyWalkingCharacterFrames.forEach((texture) => texture.destroy(false)); legacyWorkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWorkingCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWorkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWalkingCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWalkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); characterFrames = []; legacyWalkingCharacterFrames = []; legacyWorkingAlternateCharacterFrames = []; uniqueCharacterFrames = []; uniqueWorkingCharacterFrames = []; uniqueWorkingAlternateCharacterFrames = []; uniqueWalkingCharacterFrames = []; uniqueWalkingAlternateCharacterFrames = []; return; } app = next; renderedRendererHeight = initialHeight; renderedRendererResolution = initialResolution; appRef.current = next; mount.appendChild(next.canvas);
      const contextLost = (event: Event) => {
        event.preventDefault();
        app?.stop();
        if (!cancelled) readyRef.current(false);
      };
      next.canvas.addEventListener("webglcontextlost", contextLost);
      cleanupContextLoss = () => next.canvas.removeEventListener("webglcontextlost", contextLost);
      if (import.meta.env.DEV) mount.dataset.rendererResizeCount = "0"; draw(); next.ticker.maxFPS = 30;
      const frameTimes: number[] = []; let lastPerformanceSample = 0;
      next.ticker.add((ticker) => {
        if (import.meta.env.DEV) {
          frameTimes.push(ticker.deltaMS); if (frameTimes.length > 120) frameTimes.shift();
          if (ticker.lastTime - lastPerformanceSample >= 1000 && frameTimes.length) {
            const sorted = [...frameTimes].sort((a, b) => a - b); const mean = sorted.reduce((total, frame) => total + frame, 0) / sorted.length;
            mount.dataset.fps = String(Math.round(ticker.FPS)); mount.dataset.frameMeanMs = mean.toFixed(2); mount.dataset.frameP95Ms = (sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1)] ?? 0).toFixed(2); mount.dataset.frameMaxMs = (sorted.at(-1) ?? 0).toFixed(2); lastPerformanceSample = ticker.lastTime;
          }
        }
        if (motionRef.current || editingRef.current) return;
        let walking = 0; let uniqueWalking = 0; let meetingVisitors = 0; let loungeVisitors = 0; let loungeCaptionAlignedCount = 0; let stateReturnWalkers = 0; let workingMainFrames = 0; let workingAlternateFrames = 0; let recoveryWorkers = 0;
        for (const item of characters) {
          const journey = stateJourneys.get(item.id);
          if (preferencesRef.current[item.id]?.animation === false) {
            if (item.state === "WORKING" && item.workingTexture && item.sprite.texture !== item.workingTexture) item.sprite.texture = item.workingTexture;
            item.sprite.x = item.baseX; item.sprite.y = item.baseY; item.sprite.scale.x = item.baseScaleX; item.sprite.scale.y = item.baseScaleY; item.sprite.rotation = item.baseRotation; if (item.shadow) { item.shadow.x = item.baseX; item.shadow.y = item.baseY; }
            if (journey) { journey.current = { x: item.baseX, y: item.baseY }; journey.returnToDesk = false; }
            continue;
          }
          const phase = ticker.lastTime / 440 + item.index;
          if (usesIdleAmbientMovement(item.state, item.recoveryState)) {
            const idleElapsed = Math.max(0, ticker.lastTime - (ambientEpoch ?? 0));
            let frame = journey && ticker.lastTime < journey.ambientJoinAt
              ? { x: item.baseX, y: item.baseY, facing: 1 as const, walking: false, inMeetingRoom: false, inLoungeRoom: false }
              : ambientOfficeFrame(idleElapsed, item.index, { x: item.baseX, y: item.baseY - 45 }, servicesRef.current.length, decorationsRef.current, journey?.ambientRoute, journey?.loungeRoute);
            const from = journey?.current ?? { x: item.sprite.x, y: item.sprite.y };
            const routeDisplacement = Math.hypot(frame.x - from.x, frame.y - from.y);
            if ((frame.walking || routeDisplacement > 24) && !officeMovementSegmentAvailable(
              from,
              { x: frame.x, y: frame.y },
              officeCharacterBlockers(item.id, characters.map((other) => ({ id: other.id, position: { x: other.sprite.x, y: other.sprite.y } }))),
            )) {
              frame = { ...frame, x: from.x, y: from.y, walking: false, inMeetingRoom: false, inLoungeRoom: false };
            }
            const desiredTexture = frame.walking
              ? walkingCharacterFrame(idleElapsed, item.index) ? item.alternateWalkingTexture ?? item.walkingTexture : item.walkingTexture
              : item.idleTexture;
            if (desiredTexture && item.sprite.texture !== desiredTexture) item.sprite.texture = desiredTexture;
            const stride = frame.walking ? Math.abs(Math.sin(idleElapsed / 125 + item.index * 1.7)) : 0;
            const idleBreathing = frame.walking ? { scaleY: 1, bobY: 0 } : idleBreathingFrame(idleElapsed, item.index);
            setPositionIfChanged(item.sprite, frame.x, frame.y - stride * 3.2 + idleBreathing.bobY);
            setScaleIfChanged(item.sprite, characterFacingScale(item.baseScaleX, frame.facing), item.baseScaleY * (1 + stride * 0.035) * idleBreathing.scaleY);
            const rotation = item.baseRotation + (frame.walking ? Math.sin(idleElapsed / 125 + item.index * 1.7) * 0.035 : 0);
            if (item.sprite.rotation !== rotation) item.sprite.rotation = rotation;
            if (item.shadow) {
              setPositionIfChanged(item.shadow, frame.x, frame.y);
              const shadowScale = frame.walking ? 1 - stride * 0.08 : 1 + (idleBreathing.scaleY - 1) * 0.25;
              setScaleIfChanged(item.shadow, shadowScale, shadowScale);
            }
            if (journey && (journey.current.x !== frame.x || journey.current.y !== frame.y)) journey.current = { x: frame.x, y: frame.y };
            if (item.label) {
              const awayFromDesk = officeCharacterIsAwayFromDesk(frame);
              setPositionIfChanged(item.label, awayFromDesk ? frame.x : item.baseX, awayFromDesk ? frame.y + 4 : item.baseY + 60);
              if (item.labelBackground) setPositionIfChanged(item.labelBackground, item.label.x, item.label.y);
              const homeLabel = item.labelHomeText ?? "";
              const displayName = awayFromDesk && homeLabel.length > 8 ? `${homeLabel.slice(0, 7)}…` : homeLabel;
              if (item.label.text !== displayName) item.label.text = displayName;
            }
            if (item.status) setPositionIfChanged(item.status, officeCharacterIsAwayFromDesk(frame) ? frame.x : item.baseX, officeCharacterIsAwayFromDesk(frame) ? frame.y + 17 : item.baseY + 75);
            if (import.meta.env.DEV) {
              if (frame.walking) walking += 1;
              if (frame.walking && item.walkingTexture) uniqueWalking += 1;
              if (frame.inMeetingRoom) meetingVisitors += 1;
              if (frame.inLoungeRoom) {
                loungeVisitors += 1;
                if (item.label && item.status
                  && item.label.x === frame.x && item.label.y === frame.y + 4
                  && item.status.x === frame.x && item.status.y === frame.y + 17) loungeCaptionAlignedCount += 1;
              }
            }
          } else {
            if (journey?.returnToDesk) {
              const returnElapsed = ticker.lastTime - journey.returnStartedAt;
              const frame = stateReturnFrame(returnElapsed, journey.from, { x: item.baseX, y: item.baseY }, 1_300, journey.returnRoute);
              const from = journey.current;
              const routeDisplacement = Math.hypot(frame.x - from.x, frame.y - from.y);
              if ((frame.walking || routeDisplacement > 24) && !officeMovementSegmentAvailable(
                from,
                { x: frame.x, y: frame.y },
                officeCharacterBlockers(item.id, characters.map((other) => ({ id: other.id, position: { x: other.sprite.x, y: other.sprite.y } }))),
              )) continue;
              const walkingTexture = walkingCharacterFrame(returnElapsed, item.index) ? item.alternateWalkingTexture ?? item.walkingTexture : item.walkingTexture;
              const desiredTexture = frame.walking ? walkingTexture : item.idleTexture;
              if (desiredTexture && item.sprite.texture !== desiredTexture) item.sprite.texture = desiredTexture;
              const stride = frame.walking ? Math.abs(Math.sin(returnElapsed / 125 + item.index * 1.7)) : 0;
              item.sprite.x = frame.x; item.sprite.y = frame.y - stride * 3.2; item.sprite.scale.x = characterFacingScale(item.baseScaleX, frame.facing);
              item.sprite.scale.y = item.baseScaleY * (1 + stride * 0.035); item.sprite.rotation = item.baseRotation + (frame.walking ? Math.sin(returnElapsed / 125 + item.index * 1.7) * 0.035 : 0);
              if (item.shadow) { item.shadow.x = frame.x; item.shadow.y = frame.y; item.shadow.scale.set(frame.walking ? 1 - stride * 0.08 : 1); }
              journey.current = { x: frame.x, y: frame.y };
              if (import.meta.env.DEV && frame.walking) { walking += 1; stateReturnWalkers += 1; if (item.walkingTexture) uniqueWalking += 1; }
              if (!frame.walking && Math.hypot(frame.x - item.baseX, frame.y - item.baseY) <= 1) journey.returnToDesk = false;
              if (item.label) { item.label.x = frame.x; item.label.y = frame.y + 4; }
              if (item.labelBackground && item.label) { item.labelBackground.x = item.label.x; item.labelBackground.y = item.label.y; }
              if (item.status) { item.status.x = frame.x; item.status.y = frame.y + 17; }
              continue;
            }
            if (journey) journey.current = { x: item.baseX, y: item.baseY };
            if (item.state === "WORKING" || item.recoveryState === "RUNNING") {
              const workElapsed = item.state === "WORKING" ? Math.max(0, ticker.lastTime - (journey?.startedAt ?? 0)) : ticker.lastTime;
              const workPose = workingCharacterFrame(workElapsed, item.index) === 1 ? item.alternateWorkingTexture : item.workingTexture;
              if (workPose && item.sprite.texture !== workPose) item.sprite.texture = workPose;
              if (item.state === "WORKING") {
                if (import.meta.env.DEV) {
                  if (workPose === item.alternateWorkingTexture && item.alternateWorkingTexture) workingAlternateFrames += 1; else workingMainFrames += 1;
                }
              } else if (import.meta.env.DEV) recoveryWorkers += 1;
              const roleFrame = workingRoleFrame(ticker.lastTime, item.index, preferencesRef.current[item.id]?.role ?? "operator");
              item.sprite.x = item.baseX + roleFrame.x; item.sprite.y = item.baseY + roleFrame.y; item.sprite.scale.x = item.baseScaleX; item.sprite.scale.y = item.baseScaleY * roleFrame.scaleY; item.sprite.rotation = item.baseRotation + roleFrame.rotation;
            } else if (item.recoveryState === "SUCCEEDED" || item.state === "SUCCESS") {
              item.sprite.y = item.baseY + Math.max(0, Math.sin(phase * 1.5)) * -4;
              item.sprite.x = item.baseX; item.sprite.scale.x = item.baseScaleX; item.sprite.scale.y = item.baseScaleY; item.sprite.rotation = item.baseRotation;
            } else if (item.state === "WARNING" || item.state === "ERROR") {
              const signalFrame = statusSignalFrame(ticker.lastTime - (journey?.startedAt ?? ticker.lastTime), item.index, item.state);
              item.sprite.x = item.baseX + signalFrame.x; item.sprite.y = item.baseY + signalFrame.y; item.sprite.scale.x = item.baseScaleX; item.sprite.scale.y = item.baseScaleY * signalFrame.scaleY; item.sprite.rotation = item.baseRotation + signalFrame.rotation;
            } else {
              item.sprite.y = item.baseY;
              item.sprite.x = item.baseX; item.sprite.scale.x = item.baseScaleX; item.sprite.scale.y = item.baseScaleY; item.sprite.rotation = item.baseRotation;
            }
            if (item.shadow) { item.shadow.x = item.baseX; item.shadow.y = item.baseY; }
            if (item.label) { item.label.x = item.baseX; item.label.y = item.baseY + 60; }
            if (item.labelBackground && item.label) { item.labelBackground.x = item.label.x; item.labelBackground.y = item.label.y; }
            if (item.status) { item.status.x = item.baseX; item.status.y = item.baseY + 75; }
          }
        }
        if (import.meta.env.DEV) {
          mount.dataset.walkingCount = String(walking); mount.dataset.uniqueWalkingActiveCount = String(uniqueWalking); mount.dataset.workingMainFrameCount = String(workingMainFrames); mount.dataset.workingAlternateFrameCount = String(workingAlternateFrames); mount.dataset.meetingVisitors = String(meetingVisitors); mount.dataset.loungeVisitors = String(loungeVisitors); mount.dataset.loungeCaptionAlignedCount = String(loungeCaptionAlignedCount); mount.dataset.stateReturnWalkers = String(stateReturnWalkers); mount.dataset.recoveryWorkers = String(recoveryWorkers);
          mount.dataset.characterPositions = JSON.stringify(characters.map(({ id, sprite }) => ({ id, x: sprite.x, y: sprite.y })));
        }
      });
      observer = new IntersectionObserver(([entry]) => { if (!app) return; if (entry?.isIntersecting && document.visibilityState === "visible" && !motionRef.current && !editingRef.current) app.start(); else app.stop(); }); observer.observe(mount);
      const visibility = () => { if (document.visibilityState === "visible" && !motionRef.current && !editingRef.current) app?.start(); else app?.stop(); }; document.addEventListener("visibilitychange", visibility); cleanupVisibility = () => document.removeEventListener("visibilitychange", visibility);
      mount.dataset.ready = "true"; readyRef.current(true);
    } catch { if (!cancelled) readyRef.current(false); } })();
    return () => { cancelled = true; applyPanRef.current = () => undefined; cleanupVisibility(); cleanupContextLoss(); observer?.disconnect(); app?.stop(); if (appRef.current === app) appRef.current = null; app?.destroy(true, { children: true, texture: false, textureSource: false }); characterFrames.flat().forEach((texture) => texture.destroy(false)); legacyWalkingCharacterFrames.forEach((texture) => texture.destroy(false)); legacyWorkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWorkingCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWorkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWalkingCharacterFrames.forEach((texture) => texture.destroy(false)); uniqueWalkingAlternateCharacterFrames.forEach((texture) => texture.destroy(false)); characterFrames = []; legacyWalkingCharacterFrames = []; legacyWorkingAlternateCharacterFrames = []; uniqueCharacterFrames = []; uniqueWorkingCharacterFrames = []; uniqueWorkingAlternateCharacterFrames = []; uniqueWalkingCharacterFrames = []; uniqueWalkingAlternateCharacterFrames = []; mount.removeEventListener("pointerdown", down); mount.removeEventListener("pointermove", move); mount.removeEventListener("pointerup", up); mount.removeEventListener("pointercancel", up); mount.removeEventListener("keydown", keydown); };
  }, []);
  const sceneHeight = officeSceneHeight(services.length, columns);
  const staleCount = services.filter((item) => item.service.health_state === "STALE").length;
  return <div className="office-canvas-wrap"><div className="office-canvas" data-testid="office-canvas" data-stale-count={staleCount} data-scene-height={sceneHeight} ref={mountRef} style={{ aspectRatio: `1020 / ${sceneHeight}` }} role={layoutEditing ? "group" : "img"} tabIndex={layoutEditing ? 0 : undefined} aria-keyshortcuts={layoutEditing ? "ArrowLeft ArrowRight ArrowUp ArrowDown Shift+ArrowLeft Shift+ArrowRight Shift+ArrowUp Shift+ArrowDown" : undefined} aria-label={`가상 사무실, 등록된 서비스 ${services.length}개, 오래된 관측 ${staleCount}건${layoutEditing ? ". 선택된 서비스는 방향키로 이동합니다" : ""}`} /></div>;
}
