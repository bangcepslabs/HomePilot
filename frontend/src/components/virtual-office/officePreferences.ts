import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

export const officeRoles = ["operator", "engineer", "analyst", "archivist", "coordinator"] as const;
export type OfficeRole = (typeof officeRoles)[number];
export type OfficeLook = "FOLLOW_APP" | "DAY" | "NIGHT";
export type CharacterPreference = { name: string; role: OfficeRole; palette: number; bubble: boolean; animation: boolean };
export type OfficePosition = { x: number; y: number };
type OfficePreferences = {
  characters: Record<string, CharacterPreference>;
  order: string[];
  positions: Record<string, OfficePosition>;
  look: OfficeLook;
  decorations: boolean;
  columns: 3 | 4 | 5;
  zoom: number;
  pan: OfficePosition;
  getCharacter: (id: string, fallback: string) => CharacterPreference;
  saveCharacter: (id: string, preference: CharacterPreference) => void;
  setOrder: (ids: string[]) => void;
  savePositions: (positions: Record<string, OfficePosition>) => void;
  setLook: (look: OfficeLook) => void;
  setDecorations: (decorations: boolean) => void;
  setColumns: (columns: number) => void;
  setZoom: (zoom: number) => void;
  setPan: (pan: OfficePosition) => void;
  reset: () => void;
};

const validRole = (value: unknown): value is OfficeRole => typeof value === "string" && officeRoles.includes(value as OfficeRole);
export const safeDisplayName = (value: string, fallback: string) => value.replace(/[<>]/g, "").trim().slice(0, 32) || fallback.slice(0, 32);
export function normalizeCharacterPreference(value: Partial<CharacterPreference> | null | undefined, fallback: string): CharacterPreference {
  const rawPalette = value?.palette;
  const palette = typeof rawPalette === "number" && Number.isFinite(rawPalette)
    ? Math.max(-1, Math.min(29, Math.trunc(rawPalette)))
    : -1;
  return {
    name: safeDisplayName(typeof value?.name === "string" ? value.name : "", fallback),
    role: validRole(value?.role) ? value.role : "operator",
    palette,
    bubble: value?.bubble !== false,
    animation: value?.animation !== false,
  };
}
const defaults = { characters: {} as Record<string, CharacterPreference>, order: [] as string[], positions: {} as Record<string, OfficePosition>, look: "FOLLOW_APP" as OfficeLook, decorations: true, columns: 5 as 3 | 4 | 5, zoom: 1, pan: { x: 0, y: 0 } as OfficePosition };

export const useOfficePreferences = create<OfficePreferences>()(persist((set, get) => ({
  ...defaults,
  getCharacter: (id, fallback) => get().characters[id] ?? { name: fallback.slice(0, 32), role: "operator", palette: -1, bubble: true, animation: true },
  saveCharacter: (id, value) => set((state) => ({ characters: { ...state.characters, [id]: normalizeCharacterPreference(value, id) } })),
  setOrder: (ids) => set({ order: [...new Set(ids)].slice(0, 100) }),
  savePositions: (positions) => set({ positions: Object.fromEntries(Object.entries(positions).filter(([id, value]) => id.length > 0 && id.length <= 128 && Number.isFinite(value.x) && Number.isFinite(value.y)).slice(0, 100)) }),
  setLook: (look) => set({ look: look === "DAY" || look === "NIGHT" ? look : "FOLLOW_APP" }),
  setDecorations: (decorations) => set({ decorations: Boolean(decorations) }),
  setColumns: (columns) => set({ columns: columns === 3 || columns === 4 ? columns : 5 }),
  setZoom: (zoom) => set({ zoom: Math.max(0.65, Math.min(1.6, Number.isFinite(zoom) ? zoom : 1)) }),
  setPan: (pan) => set({ pan: { x: Number.isFinite(pan.x) ? Math.max(-4_096, Math.min(4_096, Math.round(pan.x))) : 0, y: Number.isFinite(pan.y) ? Math.max(-4_096, Math.min(4_096, Math.round(pan.y))) : 0 } }),
  reset: () => set(defaults),
}), { name: "homepilot.office.preferences.v1", storage: createJSONStorage(() => localStorage), version: 1, partialize: (state) => ({ characters: state.characters, order: state.order, positions: state.positions, look: state.look, decorations: state.decorations, columns: state.columns, zoom: state.zoom, pan: state.pan }) as OfficePreferences, merge: (persisted, current) => {
  const value = persisted as Partial<OfficePreferences> | undefined;
  const characters: Record<string, CharacterPreference> = {};
  for (const [id, item] of Object.entries(value?.characters ?? {})) {
    if (!id || id.length > 128 || !item || typeof item !== "object") continue;
    characters[id] = normalizeCharacterPreference(item, id);
  }
  const positions: Record<string, OfficePosition> = {};
  for (const [id, item] of Object.entries(value?.positions ?? {})) {
    if (!id || id.length > 128 || !item || typeof item !== "object") continue;
    const x = Number(item.x); const y = Number(item.y);
    if (Number.isFinite(x) && Number.isFinite(y) && x >= 64 && x <= 956 && y >= 360 && y <= 100_000) positions[id] = { x, y };
  }
  const rawPan = value?.pan as Partial<OfficePosition> | undefined;
  const pan = { x: Number(rawPan?.x), y: Number(rawPan?.y) };
  const safePan = { x: Number.isFinite(pan.x) ? Math.max(-4_096, Math.min(4_096, Math.round(pan.x))) : 0, y: Number.isFinite(pan.y) ? Math.max(-4_096, Math.min(4_096, Math.round(pan.y))) : 0 };
  return { ...current, characters, order: Array.isArray(value?.order) ? [...new Set(value.order.filter((id): id is string => typeof id === "string" && id.length <= 128))].slice(0, 100) : [], positions, look: value?.look === "DAY" || value?.look === "NIGHT" ? value.look : "FOLLOW_APP", decorations: value?.decorations !== false, columns: value?.columns === 3 || value?.columns === 4 ? value.columns : 5, zoom: Math.max(0.65, Math.min(1.6, Number(value?.zoom) || 1)), pan: safePan };
} }));
