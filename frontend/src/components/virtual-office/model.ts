import type { CharacterState, Service } from "../../lib/api";

export type OfficeState = CharacterState["state"];
export type OfficeService = { service: Service; character: CharacterState | undefined; state: OfficeState };

const knownRoles: Record<string, string> = {
  blogpilot: "콘텐츠 작가",
  publichub: "데이터 분석가",
  immich: "사진 관리자",
  homepilot: "관제실 관리자",
  "docker-collector": "서버 엔지니어",
};

export function officeState(service: Service, character?: CharacterState): OfficeState {
  if (service.health_state === "STALE" || !character) return "UNKNOWN";
  return character.state;
}

export function serviceRole(service: Service): string {
  const id = service.id.toLocaleLowerCase();
  const known = Object.entries(knownRoles).find(([key]) => id.includes(key));
  if (known) return known[1];
  return "기본 캐릭터";
}

export function officeLayout(count: number, columns = 5) {
  const safeCount = Math.max(0, count);
  const safeColumns = Math.max(1, columns);
  const rowColumns = Math.min(safeColumns, safeCount || 1);
  const layoutColumns = safeCount > safeColumns ? safeColumns : rowColumns;
  const firstColumnX = (1020 - (layoutColumns - 1) * 182) / 2;
  return Array.from({ length: safeCount }, (_, index) => ({
    index,
    x: firstColumnX + (index % safeColumns) * 182,
    y: 360 + Math.floor(index / safeColumns) * 126,
  }));
}

export function automaticCharacterAppearances(ids: string[]): Map<string, number> {
  const appearances = new Map<string, number>();
  const used = new Set<number>();
  for (const id of [...new Set(ids)].sort()) {
    const hash = [...id].reduce((value, char) => (value * 31 + char.charCodeAt(0)) >>> 0, 7);
    let appearance = hash % 30;
    if (used.size < 30) {
      while (used.has(appearance)) appearance = (appearance + 1) % 30;
      used.add(appearance);
    }
    appearances.set(id, appearance);
  }
  return appearances;
}

export function officeSceneHeight(count: number, columns = 5): number {
  const rows = Math.ceil(Math.max(0, count) / Math.max(1, columns));
  // Leave space after the last desk for both the service name and state label.
  return Math.max(510, 342 + rows * 126 + 40);
}

export function combineOfficeServices(services: Service[], characters: CharacterState[]): OfficeService[] {
  const byId = new Map(characters.map((character) => [character.service_id, character]));
  return services.map((service) => {
    const character = byId.get(service.id);
    return { service, character, state: officeState(service, character) };
  });
}
