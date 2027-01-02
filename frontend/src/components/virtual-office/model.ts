import type { CharacterState, Service } from "../../lib/api";
import type { OfficeRole } from "./officePreferences";

export type OfficeState = CharacterState["state"];
export type OfficeService = { service: Service; character: CharacterState | undefined; state: OfficeState };

export type IdleWalkFrame = { x: number; y: number; facing: -1 | 1; walking: boolean };
export type OfficePosition = { x: number; y: number };
export type OfficeObstacle = OfficePosition & { halfWidth?: number; halfHeight?: number };
export type AmbientOfficeFrame = OfficePosition & { facing: -1 | 1; walking: boolean; inMeetingRoom: boolean; inLoungeRoom?: boolean };

/** Captions follow a character while it is outside its assigned desk area. */
export function officeCharacterIsAwayFromDesk(frame: Pick<AmbientOfficeFrame, "walking" | "inMeetingRoom" | "inLoungeRoom">): boolean {
  return frame.walking || frame.inMeetingRoom || frame.inLoungeRoom === true;
}
export type WorkingRoleFrame = { x: number; y: number; rotation: number; scaleY: number };
export type OfficeReturnReservation = {
  startAt: number;
  from: OfficePosition;
  workstation: OfficePosition;
  route: OfficePosition[];
  durationMs: number;
};
export type OfficeAmbientReservation = {
  index: number;
  home: OfficePosition;
  serviceCount: number;
  elapsedAtRequest: number;
  joinDelayMs?: number;
  decorations: boolean;
  route?: OfficePosition[];
  loungeRoute?: OfficePosition[];
};
export const officeMeetingSeats: OfficePosition[] = [
  { x: 470, y: 70 }, { x: 530, y: 70 }, { x: 590, y: 70 },
  { x: 500, y: 165 }, { x: 560, y: 165 },
];

type RouteGeometry = { coordinates: number[]; lengths: number[]; totalDistance: number };
const routeGeometryCache = new WeakMap<OfficePosition[], RouteGeometry>();

/** Reuse route distances during animation ticks while detecting in-place layout edits. */
function routeGeometry(route: OfficePosition[]): RouteGeometry {
  let cached = routeGeometryCache.get(route);
  let unchanged = cached?.coordinates.length === route.length * 2;
  if (unchanged && cached) {
    for (let index = 0; index < route.length; index += 1) {
      const point = route[index]!;
      if (cached.coordinates[index * 2] !== point.x || cached.coordinates[index * 2 + 1] !== point.y) {
        unchanged = false;
        break;
      }
    }
  }
  if (unchanged && cached) return cached;

  const coordinates = new Array<number>(route.length * 2);
  const lengths = new Array<number>(Math.max(0, route.length - 1));
  let totalDistance = 0;
  for (let index = 0; index < route.length; index += 1) {
    const point = route[index]!;
    coordinates[index * 2] = point.x;
    coordinates[index * 2 + 1] = point.y;
    if (index === 0) continue;
    const previous = route[index - 1]!;
    const length = Math.hypot(point.x - previous.x, point.y - previous.y);
    lengths[index - 1] = length;
    totalDistance += length;
  }
  cached = { coordinates, lengths, totalDistance };
  routeGeometryCache.set(route, cached);
  return cached;
}

function sampleRoute(route: OfficePosition[], geometry: RouteGeometry, distance: number): { from: OfficePosition; to: OfficePosition; part: number; segment: number } {
  let traversed = 0;
  let segment = 0;
  for (; segment < geometry.lengths.length - 1; segment += 1) {
    const segmentLength = geometry.lengths[segment]!;
    if (distance <= traversed + segmentLength) break;
    traversed += segmentLength;
  }
  const segmentLength = geometry.lengths[segment] ?? 0;
  const part = segmentLength > 0 ? Math.max(0, Math.min(1, (distance - traversed) / segmentLength)) : 1;
  return { from: route[segment]!, to: route[segment + 1]!, part, segment };
}

export function walkingCharacterFrame(elapsedMs: number, index: number): 0 | 1 {
  return Math.floor(elapsedMs / 180 + index * 1.7) % 2 === 0 ? 0 : 1;
}

/** Small, individually phased breathing motion for a stationary IDLE character. */
export function idleBreathingFrame(elapsedMs: number, index: number): { scaleY: number; bobY: number } {
  const phase = elapsedMs * (2 * Math.PI / 5_200) + index * 1.73;
  const breath = Math.sin(phase);
  return { scaleY: 1 + breath * 0.008, bobY: breath * 0.42 };
}

/** Slow, staggered work-pose changes remain separate from walking cadence. */
export function workingCharacterFrame(elapsedMs: number, index: number): 0 | 1 {
  const cycleMs = 2_400;
  const phaseOffset = ((index * 317) % cycleMs + cycleMs) % cycleMs;
  const phase = ((elapsedMs + phaseOffset) % cycleMs + cycleMs) % cycleMs;
  return phase >= 400 && phase < 1_600 ? 1 : 0;
}

export function characterFacingScale(baseScale: number, facing: -1 | 1): number {
  return Math.abs(baseScale) * facing;
}

/** Role-specific secondary motion applies only to an API-confirmed WORKING character. */
export function workingRoleFrame(elapsedMs: number, index: number, role: OfficeRole): WorkingRoleFrame {
  const offset = index * 0.73;
  switch (role) {
    case "operator": {
      const tap = Math.sin(elapsedMs / 155 + offset);
      const typing = Math.sin(elapsedMs / 92 + offset * 1.7);
      return { x: typing * 1.8, y: -Math.abs(tap) * 2.2, rotation: typing * 0.028, scaleY: 1 - Math.abs(typing) * 0.012 };
    }
    case "engineer": {
      const inspect = Math.sin(elapsedMs / 610 + offset);
      return { x: inspect * 1.4, y: -Math.max(0, inspect) * 1.1, rotation: inspect * 0.065, scaleY: 1 + inspect * 0.012 };
    }
    case "analyst": {
      const scan = Math.sin(elapsedMs / 940 + offset);
      return { x: scan * 1.1, y: Math.cos(elapsedMs / 670 + offset) * -1.5, rotation: scan * 0.052, scaleY: 1 };
    }
    case "archivist": {
      const write = Math.sin(elapsedMs / 245 + offset);
      return { x: write * 0.9, y: -Math.max(0, write) * 1.8, rotation: write * 0.038, scaleY: 1 - Math.max(0, write) * 0.008 };
    }
    case "coordinator": {
      const gesture = Math.sin(elapsedMs / 520 + offset);
      return { x: gesture * 2.4, y: Math.cos(elapsedMs / 740 + offset) * -0.9, rotation: gesture * 0.075, scaleY: 1 + Math.max(0, gesture) * 0.014 };
    }
  }
}

/** Small character-status motion; it never changes the supplied service or task state. */
export function statusSignalFrame(elapsedMs: number, index: number, state: "WARNING" | "ERROR"): WorkingRoleFrame {
  const safeElapsed = Math.max(0, Number.isFinite(elapsedMs) ? elapsedMs : 0);
  const offset = index * 0.83;
  if (state === "WARNING") {
    const phase = safeElapsed / 520 + offset;
    const look = Math.sin(phase);
    return { x: look * 1.25, y: -Math.max(0, Math.cos(phase)) * 0.8, rotation: look * 0.045, scaleY: 1 - Math.abs(look) * 0.008 };
  }
  const decay = Math.exp(-safeElapsed / 520);
  const shake = Math.sin(safeElapsed / 48 + offset) * decay;
  return { x: shake * 2.2, y: -Math.abs(shake) * 0.7, rotation: shake * 0.06, scaleY: 1 - Math.abs(shake) * 0.012 };
}

export type RecoveryVisualState = "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED" | "BLOCKED" | "UNKNOWN" | "SIMULATED";

/** Keep recovery activity visually distinct from service health and task state. */
export function recoveryVisualState(status: string | null | undefined): RecoveryVisualState | null {
  switch (status) {
    case "REQUESTED":
    case "AWAITING_APPROVAL":
    case "APPROVED":
    case "QUEUED":
      return "PENDING";
    case "RUNNING":
    case "VERIFYING":
      return "RUNNING";
    case "SUCCEEDED":
      return "SUCCEEDED";
    case "FAILED":
      return "FAILED";
    case "REJECTED":
    case "CANCELLED":
    case "EXPIRED":
    case "BLOCKED":
    case "CIRCUIT_OPEN":
      return "BLOCKED";
    case "UNKNOWN_OUTCOME":
      return "UNKNOWN";
    case "SIMULATED":
      return "SIMULATED";
    default:
      return status ? "UNKNOWN" : null;
  }
}

/** Leave decorative rooms for any observed non-idle or recovery activity. */
export function shouldReturnToDesk(
  state: OfficeState,
  recoveryState: RecoveryVisualState | null,
  from: OfficePosition,
  workstation: OfficePosition,
): boolean {
  return (state !== "IDLE" || recoveryState !== null)
    && Math.hypot(from.x - workstation.x, from.y - workstation.y) > 8;
}

/** Decorative room visits are reserved for services with no recovery activity. */
export function usesIdleAmbientMovement(state: string, recoveryState: RecoveryVisualState | null): boolean {
  return state === "IDLE" && recoveryState === null;
}

/** Decorative movement stays inside each workstation bay and never changes service/task state. */
export function idleWalkFrame(elapsedMs: number, index: number): IdleWalkFrame {
  const cycleMs = 14_000;
  const phaseOffset = ((index * 1_733) % cycleMs + cycleMs) % cycleMs;
  const time = ((elapsedMs + phaseOffset) % cycleMs + cycleMs) % cycleMs;
  const smooth = (value: number) => value * value * (3 - 2 * value);
  let x: number;
  let direction: -1 | 1;
  let walking = false;
  let progress = 0;

  if (time >= 4_000 && time < 6_000) {
    progress = (time - 4_000) / 2_000;
    x = 28 * smooth(progress);
    direction = 1;
    walking = true;
  } else if (time >= 8_000 && time < 10_000) {
    progress = (time - 8_000) / 2_000;
    x = 28 - 56 * smooth(progress);
    direction = -1;
    walking = true;
  } else if (time >= 12_000) {
    progress = (time - 12_000) / 2_000;
    x = -28 + 28 * smooth(progress);
    direction = 1;
    walking = true;
  } else {
    x = time >= 10_000 ? -28 : time >= 6_000 ? 28 : 0;
    direction = time >= 6_000 && time < 8_000 ? 1 : -1;
  }

  const step = walking ? Math.abs(Math.sin(progress * Math.PI * 6)) : 0;
  return { x, y: walking ? -step * 2.2 : 0, facing: direction, walking };
}

/**
 * Decorative, deterministic route from an idle character's desk to the meeting room.
 * It changes only the rendered position; callers must keep the observed service state intact.
 */
export function ambientOfficeFrame(
  elapsedMs: number,
  index: number,
  home: OfficePosition,
  serviceCount: number,
  decorations = true,
  plannedRoute?: OfficePosition[],
  plannedLoungeRoute?: OfficePosition[],
): AmbientOfficeFrame {
  const groupSize = 5;
  const group = Math.floor(Math.max(0, index) / groupSize);
  const slot = Math.max(0, index) % groupSize;
  const routeMs = 1_500;
  const visitMs = 3_000;
  const travelMs = 1_500;
  const memberGapMs = 7_000;
  const groupGapMs = 40_000;
  const groups = Math.max(1, Math.ceil(Math.max(1, serviceCount) / groupSize));
  const cycleMs = groups * (plannedLoungeRoute ? groupGapMs * 2 : groupGapMs);
  const groupGap = plannedLoungeRoute ? groupGapMs * 2 : groupGapMs;
  const offset = (group * groupGap + slot * memberGapMs) % cycleMs;
  const time = ((elapsedMs - offset) % cycleMs + cycleMs) % cycleMs;
  const loungeStartMs = groupGapMs;
  const isLoungeVisit = Boolean(plannedLoungeRoute)
    && time >= loungeStartMs && time < loungeStartMs + routeMs + visitMs + travelMs;
  const isMeetingVisit = time < routeMs + visitMs + travelMs;
  if (!isLoungeVisit && !isMeetingVisit) {
    return { x: home.x, y: home.y + 45, facing: 1, walking: false, inMeetingRoom: false, inLoungeRoom: false };
  }
  const visitTime = isLoungeVisit ? time - loungeStartMs : time;
  const target = isLoungeVisit ? plannedLoungeRoute?.at(-1) : officeMeetingSeats[slot]!;
  const aisleY = 300;
  const doorX = 530;
  const approachX = decorations
    ? home.x < 120 ? 140 : home.x > 900 ? 880 : home.x
    : home.x;
  const smooth = (value: number) => value * value * (3 - 2 * value);
  const activeRoute = isLoungeVisit ? plannedLoungeRoute : plannedRoute;
  if (activeRoute !== undefined && activeRoute.length < 2) {
    return { x: home.x, y: home.y + 45, facing: 1, walking: false, inMeetingRoom: false };
  }
  const route = activeRoute ?? [
    { x: home.x, y: home.y + 45 },
    { x: approachX, y: home.y + 45 },
    { x: approachX, y: aisleY },
    { x: doorX, y: aisleY },
    { x: doorX, y: 190 },
    { x: target!.x, y: 190 },
    target!,
  ];
  const frameAt = (progress: number): AmbientOfficeFrame => {
    const geometry = routeGeometry(route);
    const distance = smooth(Math.max(0, Math.min(1, progress))) * geometry.totalDistance;
    const { from, to, part } = sampleRoute(route, geometry, distance);
    return {
      x: from.x + (to.x - from.x) * part,
      y: from.y + (to.y - from.y) * part,
      facing: to.x < from.x ? -1 : 1,
      walking: true,
      inMeetingRoom: false,
    };
  };

  if (visitTime < routeMs) return { ...frameAt(visitTime / routeMs), inLoungeRoom: false };
  if (visitTime < routeMs + visitMs) return { ...target!, facing: 1, walking: false, inMeetingRoom: !isLoungeVisit, inLoungeRoom: isLoungeVisit };
  if (visitTime < routeMs + visitMs + travelMs) {
    const reverse = frameAt(1 - (visitTime - routeMs - visitMs) / travelMs);
    return { ...reverse, facing: reverse.facing === 1 ? -1 : 1, inLoungeRoom: false };
  }
  return { x: home.x, y: home.y + 45, facing: 1, walking: false, inMeetingRoom: false, inLoungeRoom: false };
}

/** Align a newly idle character to the next global visit slot without joining mid-route. */
export function nextAmbientJoinAt(
  requestedAt: number,
  epoch: number,
  candidate: Pick<OfficeAmbientReservation, "index" | "home" | "serviceCount" | "decorations" | "route" | "loungeRoute">,
  returns: OfficeReturnReservation[] = [],
): number {
  const groupSize = 5;
  const group = Math.floor(Math.max(0, candidate.index) / groupSize);
  const slot = Math.max(0, candidate.index) % groupSize;
  const hasLounge = Boolean(candidate.loungeRoute);
  const groupGapMs = hasLounge ? 80_000 : 40_000;
  const cycleMs = Math.max(1, Math.ceil(Math.max(1, candidate.serviceCount) / groupSize)) * groupGapMs;
  const baseOffset = group * groupGapMs + slot * 7_000;
  const offsets = hasLounge ? [baseOffset, baseOffset + 40_000] : [baseOffset];
  const latestReturnEnd = returns.reduce(
    (latest, reservation) => Math.max(latest, reservation.startAt + reservation.durationMs),
    requestedAt,
  );
  const searchUntil = latestReturnEnd + cycleMs;
  const elapsedNow = requestedAt - epoch;
  const slots: number[] = [];
  for (const offset of offsets) {
    const cycle = elapsedNow < offset ? 0 : Math.floor((elapsedNow - offset) / cycleMs) + 1;
    for (let at = epoch + offset + cycle * cycleMs; at <= searchUntil; at += cycleMs) {
      slots.push(at);
    }
  }
  slots.sort((a, b) => a - b);
  for (const at of slots) {
    let safe = true;
    for (let time = requestedAt; time <= at + 6_000; time += 10) {
      const candidateFrame = time < at
        ? { x: candidate.home.x, y: candidate.home.y + 45 }
        : ambientOfficeFrame(
          time - epoch,
          candidate.index,
          candidate.home,
          candidate.serviceCount,
          candidate.decorations,
          candidate.route,
          candidate.loungeRoute,
        );
      for (const reservation of returns) {
        if (time < reservation.startAt || time > reservation.startAt + reservation.durationMs) continue;
        const returnFrame = stateReturnFrame(
          time - reservation.startAt,
          reservation.from,
          reservation.workstation,
          reservation.durationMs,
          reservation.route,
        );
        if (Math.abs(candidateFrame.x - returnFrame.x) < 60
            && Math.abs(candidateFrame.y - returnFrame.y) < 64) {
          safe = false;
          break;
        }
      }
      if (!safe) break;
    }
    if (safe) return at;
  }
  return searchUntil;
}

/** Walk an API-confirmed character back to its own desk through the open central aisle. */
export function stateReturnFrame(
  elapsedMs: number,
  from: OfficePosition,
  workstation: OfficePosition,
  durationMs = 1_300,
  plannedRoute?: OfficePosition[],
): IdleWalkFrame {
  const duration = Math.max(1, durationMs);
  if (elapsedMs < 0) return { ...from, facing: from.x <= workstation.x ? 1 : -1, walking: false };
  const progress = Math.max(0, Math.min(1, elapsedMs / duration));
  if (plannedRoute !== undefined && plannedRoute.length < 2) {
    return { ...from, facing: from.x <= workstation.x ? 1 : -1, walking: false };
  }
  if (progress >= 1) return { ...workstation, facing: from.x <= workstation.x ? 1 : -1, walking: false };

  const approachX = workstation.x < 120 ? 140 : workstation.x > 900 ? 880 : workstation.x;
  const aisleY = 300;
  const route = plannedRoute ?? (from.y < 190
    ? [from, { x: 530, y: 190 }, { x: 530, y: aisleY }, { x: approachX, y: aisleY }, { x: approachX, y: workstation.y }, workstation]
    : [from, { x: from.x, y: aisleY }, { x: approachX, y: aisleY }, { x: approachX, y: workstation.y }, workstation]);
  const easedProgress = progress * progress * (3 - 2 * progress);
  const geometry = routeGeometry(route);
  const distance = easedProgress * geometry.totalDistance;
  const { from: start, to: end, part, segment } = sampleRoute(route, geometry, distance);
  const direction: -1 | 1 = end.x < start.x ? -1 : end.x > start.x ? 1 : segment > 0 && route[segment - 1]!.x > start.x ? -1 : 1;
  const stride = Math.abs(Math.sin(progress * Math.PI * 10));
  return {
    x: start.x + (end.x - start.x) * part,
    y: start.y + (end.y - start.y) * part - stride * 2,
    facing: direction,
    walking: true,
  };
}

/** Find the earliest safe start time without serializing routes that stay apart. */
export function scheduleOfficeReturn(
  requestedAt: number,
  candidate: Omit<OfficeReturnReservation, "startAt">,
  reservations: OfficeReturnReservation[],
  ambientReservations: OfficeAmbientReservation[] = [],
): number | undefined {
  const durationMs = Math.max(1, candidate.durationMs);
  const sampleIntervalMs = 10;
  const latestReservationEnd = reservations.reduce((latest, reservation) => Math.max(latest, reservation.startAt + Math.max(1, reservation.durationMs)), requestedAt);
  const maxDelayMs = Math.max(60_000, latestReservationEnd - requestedAt + durationMs);
  for (let delay = 0; delay <= maxDelayMs; delay += sampleIntervalMs) {
    const startAt = requestedAt + delay;
    let safe = true;
    for (const reservation of reservations) {
      const existingDurationMs = Math.max(1, reservation.durationMs);
      const overlapStart = Math.max(requestedAt, Math.min(startAt, reservation.startAt));
      const overlapEnd = Math.min(startAt + durationMs, reservation.startAt + existingDurationMs);
      if (overlapEnd < overlapStart) continue;
      for (let time = overlapStart; time <= overlapEnd; time += sampleIntervalMs) {
        const candidateFrame = stateReturnFrame(time - startAt, candidate.from, candidate.workstation, durationMs, candidate.route);
        const existingFrame = stateReturnFrame(time - reservation.startAt, reservation.from, reservation.workstation, existingDurationMs, reservation.route);
        if (Math.abs(candidateFrame.x - existingFrame.x) < 60 && Math.abs(candidateFrame.y - existingFrame.y) < 64) {
          safe = false;
          break;
        }
      }
      if (!safe) break;
    }
    if (safe && ambientReservations.length) {
      // Negative elapsed time keeps the candidate at its current position, so
      // the same bounded sample covers both queue waiting and the actual route.
      for (let time = requestedAt; time <= startAt + durationMs; time += sampleIntervalMs) {
        const candidateFrame = stateReturnFrame(
          time - startAt,
          candidate.from,
          candidate.workstation,
          durationMs,
          candidate.route,
        );
        for (const reservation of ambientReservations) {
          const ambientFrame = time < requestedAt + (reservation.joinDelayMs ?? 0)
            ? { x: reservation.home.x, y: reservation.home.y + 45 }
            : ambientOfficeFrame(
              reservation.elapsedAtRequest + time - requestedAt,
              reservation.index,
              reservation.home,
              reservation.serviceCount,
              reservation.decorations,
              reservation.route,
              reservation.loungeRoute,
            );
          if (Math.abs(candidateFrame.x - ambientFrame.x) < 60
              && Math.abs(candidateFrame.y - ambientFrame.y) < 64) {
            safe = false;
            break;
          }
        }
        if (!safe) break;
      }
    }
    if (safe) return startAt;
  }
  // Never release an unchecked fallback. The caller keeps the character at
  // its current position instead of executing a route that may overlap.
  return undefined;
}

/** Schedule several layout-replanned returns against each other and existing movement. */
export function scheduleOfficeReturnBatch(
  requestedAt: number,
  candidates: Array<Omit<OfficeReturnReservation, "startAt">>,
  existingReservations: OfficeReturnReservation[] = [],
): Array<OfficeReturnReservation | undefined> {
  const reservations = [...existingReservations];
  return candidates.map((candidate) => {
    const startAt = scheduleOfficeReturn(requestedAt, candidate, reservations);
    if (startAt === undefined) return undefined;
    const reservation = { ...candidate, startAt };
    reservations.push(reservation);
    return reservation;
  });
}

/** Plan once at a state transition, avoiding other desks and fixed decor. */
export function planOfficeRoute(
  from: OfficePosition,
  target: OfficePosition,
  desks: OfficePosition[],
  fixedObstacles: OfficeObstacle[] = [],
  height = 1_400,
): OfficePosition[] | undefined {
  const occupied = desks.filter((desk) => Math.hypot(desk.x - target.x, desk.y - target.y) > 1);
  const step = 16;
  const minX = 64;
  const maxX = 956;
  const minY = 40;
  const maxY = Math.max(500, height - 32);
  const key = (x: number, y: number) => `${x},${y}`;
  const motionMargin = 4;
  const start = { x: Math.round((from.x - minX) / step), y: Math.round((from.y - minY) / step) };
  const end = { x: Math.round((target.x - minX) / step), y: Math.round((target.y - minY) / step) };
  const point = (node: { x: number; y: number }): OfficePosition => ({ x: minX + node.x * step, y: minY + node.y * step });
  const validPosition = (position: OfficePosition) => {
    return position.x >= minX && position.x <= maxX && position.y >= minY && position.y <= maxY
      // Sprite frames are 60px tall and can bob 3.2px while walking. Reserve a
      // symmetric 64px baseline envelope so routed characters cannot overlap a
      // stationary character at a neighboring desk.
      && occupied.every((desk) => {
        const horizontal = Math.abs(position.x - desk.x);
        const vertical = Math.abs(position.y - desk.y);
        const clearOfSprite = horizontal >= 64 || vertical >= 64;
        const clearOfDesk = horizontal >= 72 + motionMargin
          || position.y < desk.y - 32 - motionMargin
          || position.y > desk.y + 56 + motionMargin;
        return clearOfSprite && clearOfDesk;
      })
      && fixedObstacles.every((obstacle) =>
        Math.abs(position.x - obstacle.x) >= (obstacle.halfWidth ?? 60) + motionMargin
        || Math.abs(position.y - obstacle.y) >= (obstacle.halfHeight ?? 66) + motionMargin,
      );
  };
  const valid = (node: { x: number; y: number }) => validPosition(point(node));
  const segmentClear = (fromPosition: OfficePosition, toPosition: OfficePosition) => {
    const distance = Math.hypot(toPosition.x - fromPosition.x, toPosition.y - fromPosition.y);
    const steps = Math.max(1, Math.ceil(distance / 4));
    for (let index = 1; index < steps; index += 1) {
      const progress = index / steps;
      if (!validPosition({
        x: fromPosition.x + (toPosition.x - fromPosition.x) * progress,
        y: fromPosition.y + (toPosition.y - fromPosition.y) * progress,
      })) return false;
    }
    return true;
  };
  const nearestValid = (origin: { x: number; y: number }, exact: OfficePosition, connectorEndsAtExact: boolean) => {
    const candidates: Array<{ x: number; y: number; distance: number }> = [];
    for (let radius = 0; radius <= 8; radius += 1) {
      for (let dx = -radius; dx <= radius; dx += 1) for (let dy = -radius; dy <= radius; dy += 1) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) !== radius) continue;
        const candidate = { x: origin.x + dx, y: origin.y + dy };
        const candidatePosition = point(candidate);
        // Room seats and workstation targets may intentionally sit within the
        // visual footprint of their own furniture. In that case the endpoint
        // connector is part of entering/leaving that reserved destination.
        const connectorClear = !validPosition(exact) || (connectorEndsAtExact
          ? segmentClear(exact, candidatePosition)
          : segmentClear(candidatePosition, exact));
        if (valid(candidate) && connectorClear) candidates.push({ ...candidate, distance: dx * dx + dy * dy });
      }
      if (candidates.length) {
        const nearest = candidates.sort((a, b) => a.distance - b.distance)[0]!;
        return { x: nearest.x, y: nearest.y };
      }
    }
    return undefined;
  };
  const startNode = nearestValid(start, from, true);
  const endNode = nearestValid(end, target, false);
  if (!startNode || !endNode) return undefined;
  const startKey = key(startNode.x, startNode.y);
  const endKey = key(endNode.x, endNode.y);
  const open = [startNode];
  let cursorIndex = 0;
  const cameFrom = new Map<string, string>();
  const nodes = new Map([[startKey, startNode]]);
  const closed = new Set<string>([startKey]);
  const neighbors = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]] as const;
  while (cursorIndex < open.length) {
    const current = open[cursorIndex++]!;
    const currentKey = key(current.x, current.y);
    if (currentKey === endKey) {
      const path = [endNode];
      let cursor = endKey;
      while (cameFrom.has(cursor)) { cursor = cameFrom.get(cursor)!; path.push(nodes.get(cursor)!); }
      path.reverse();
      const compact = [from, ...path.map(point), target];
      return compact.filter((position, index) => index === 0 || Math.hypot(position.x - compact[index - 1]!.x, position.y - compact[index - 1]!.y) > 1);
    }
    for (const [dx, dy] of neighbors) {
      const next = { x: current.x + dx, y: current.y + dy };
      const nextKey = key(next.x, next.y);
      if (closed.has(nextKey) || !valid(next)) continue;
      if (dx !== 0 && dy !== 0 && (!valid({ x: current.x + dx, y: current.y }) || !valid({ x: current.x, y: current.y + dy }))) continue;
      if (!segmentClear(point(current), point(next))) continue;
      cameFrom.set(nextKey, currentKey); nodes.set(nextKey, next); closed.add(nextKey); open.push(next);
    }
  }
  return undefined;
}

function officeDeskExits(home: OfficePosition, desks: OfficePosition[], fixedObstacles: OfficeObstacle[]) {
  const candidates = [
    { x: home.x + 72, y: home.y },
    { x: home.x - 72, y: home.y },
    { x: home.x, y: home.y - 72 },
    { x: home.x, y: home.y + 72 },
  ];
  const otherDesks = desks.filter((desk) => desk.x !== home.x || desk.y !== home.y);
  return candidates.filter((candidate) => {
    if (candidate.x < OFFICE_MIN_X || candidate.x > OFFICE_MAX_X || candidate.y < 40) return false;
    if (otherDesks.some((desk) => {
      const horizontal = Math.abs(candidate.x - desk.x);
      const vertical = Math.abs(candidate.y - desk.y);
      return (horizontal < 64 && vertical < 64)
        || (horizontal < 76 && vertical >= -36 && vertical <= 60);
    })) return false;
    return fixedObstacles.every((obstacle) => {
      const halfWidth = obstacle.halfWidth ?? 60;
      const halfHeight = obstacle.halfHeight ?? 66;
      const horizontalOverlap = Math.abs(candidate.x - obstacle.x) < 30 + halfWidth;
      const verticalOverlap = candidate.y > obstacle.y - halfHeight && candidate.y - 64 < obstacle.y + halfHeight;
      return !horizontalOverlap || !verticalOverlap;
    });
  });
}

/** Check the full swept exit segment, not only its clear endpoint. */
function officeDeskExitSegmentClear(
  home: OfficePosition,
  exit: OfficePosition,
  desks: OfficePosition[],
  fixedObstacles: OfficeObstacle[],
): boolean {
  const otherDesks = desks.filter((desk) => desk.x !== home.x || desk.y !== home.y);
  const distance = Math.hypot(exit.x - home.x, exit.y - home.y);
  const steps = Math.max(1, Math.ceil(distance / 4));
  for (let index = 1; index <= steps; index += 1) {
    const progress = index / steps;
    const position = {
      x: home.x + (exit.x - home.x) * progress,
      y: home.y + (exit.y - home.y) * progress,
    };
    const clearOfDesk = otherDesks.every((desk) => {
      const horizontal = Math.abs(position.x - desk.x);
      const vertical = Math.abs(position.y - desk.y);
      return (horizontal >= 64 || vertical >= 64)
        && (horizontal >= 76 || position.y < desk.y - 36 || position.y > desk.y + 60);
    });
    const clearOfFurniture = fixedObstacles.every((obstacle) =>
      Math.abs(position.x - obstacle.x) >= (obstacle.halfWidth ?? 60) + 4
      || Math.abs(position.y - obstacle.y) >= (obstacle.halfHeight ?? 66) + 4,
    );
    if (!clearOfDesk || !clearOfFurniture) return false;
  }
  return true;
}

/** Route from a workstation around its own chair/neighboring sprites before entering shared space. */
export function planOfficeDepartureRoute(
  home: OfficePosition,
  target: OfficePosition,
  desks: OfficePosition[],
  fixedObstacles: OfficeObstacle[] = [],
  height = 1_400,
): OfficePosition[] | undefined {
  for (const exit of officeDeskExits(home, desks, fixedObstacles)) {
    if (!officeDeskExitSegmentClear(home, exit, desks, fixedObstacles)) continue;
    const route = planOfficeRoute(exit, target, desks, fixedObstacles, height);
    if (route) return [home, ...route];
  }
  return undefined;
}

/** Return through a collision-free side of the workstation, not across a neighboring chair. */
export function planOfficeReturnRoute(
  from: OfficePosition,
  home: OfficePosition,
  desks: OfficePosition[],
  fixedObstacles: OfficeObstacle[] = [],
  height = 1_400,
): OfficePosition[] | undefined {
  for (const exit of officeDeskExits(home, desks, fixedObstacles)) {
    if (!officeDeskExitSegmentClear(home, exit, desks, fixedObstacles)) continue;
    const route = planOfficeRoute(from, exit, desks, fixedObstacles, height);
    if (route) return [...route, home];
  }
  return undefined;
}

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

const OFFICE_MIN_X = 64;
const OFFICE_MAX_X = 956;
const OFFICE_MIN_Y = 360;
const OFFICE_HORIZONTAL_CLEARANCE = 128;
const OFFICE_MOTION_CLEARANCE = 56;
// The procedural workstation group extends 101px below its anchor (chair included).
// Keep 7px of additional breathing room so vertically adjacent desks cannot touch.
const OFFICE_VERTICAL_CLEARANCE = 108;

export function isOfficePosition(value: unknown, height: number): value is OfficePosition {
  if (!value || typeof value !== "object") return false;
  const position = value as Partial<OfficePosition>;
  return Number.isFinite(position.x) && Number.isFinite(position.y)
    && position.x! >= OFFICE_MIN_X && position.x! <= OFFICE_MAX_X
    && position.y! >= OFFICE_MIN_Y && position.y! <= height - 48;
}

export function isOfficePositionAvailable(
  position: OfficePosition,
  occupied: OfficePosition[],
  fixedObstacles: OfficeObstacle[] = [],
): boolean {
  const clear = (other: OfficePosition) =>
    Math.abs(position.x - other.x) >= OFFICE_HORIZONTAL_CLEARANCE
    || Math.abs(position.y - other.y) >= OFFICE_VERTICAL_CLEARANCE;
  return occupied.every(clear) && fixedObstacles.every((other) => {
    const halfWidth = other.halfWidth ?? 52;
    const halfHeight = other.halfHeight ?? 58;
    return Math.abs(position.x - other.x) >= halfWidth || Math.abs(position.y - other.y) >= halfHeight;
  });
}

/** Return current rendered positions for layout-edit collision checks. */
export function officeCharacterBlockers(
  targetId: string,
  characters: Array<{ id: string; position: OfficePosition }>,
): OfficePosition[] {
  return characters.filter((character) => character.id !== targetId).map(({ position }) => position);
}

/** Test a segment against one character clearance envelope without allocating interval arrays. */
function movementIntersectsCharacter(from: OfficePosition, to: OfficePosition, x: number, y: number): boolean {
  const xLower = x - OFFICE_MOTION_CLEARANCE;
  const xUpper = x + OFFICE_MOTION_CLEARANCE;
  const yLower = y - OFFICE_MOTION_CLEARANCE;
  const yUpper = y + OFFICE_MOTION_CLEARANCE;
  const deltaX = to.x - from.x;
  const deltaY = to.y - from.y;
  let xEntry = -Infinity;
  let xExit = Infinity;
  let yEntry = -Infinity;
  let yExit = Infinity;

  if (deltaX === 0) {
    if (from.x <= xLower || from.x >= xUpper) return false;
  } else {
    const first = (xLower - from.x) / deltaX;
    const second = (xUpper - from.x) / deltaX;
    xEntry = Math.min(first, second);
    xExit = Math.max(first, second);
  }
  if (deltaY === 0) {
    if (from.y <= yLower || from.y >= yUpper) return false;
  } else {
    const first = (yLower - from.y) / deltaY;
    const second = (yUpper - from.y) / deltaY;
    yEntry = Math.min(first, second);
    yExit = Math.max(first, second);
  }
  return Math.max(xEntry, yEntry, 0) < Math.min(xExit, yExit, 1);
}

/** Reject a movement step whose line segment crosses another character's clearance envelope. */
export function officeMovementSegmentAvailable(
  from: OfficePosition,
  to: OfficePosition,
  occupied: OfficePosition[],
): boolean {
  for (const other of occupied) {
    if (movementIntersectsCharacter(from, to, other.x, other.y)) return false;
  }
  return true;
}

/** Hot-path collision check reads live sprite coordinates without allocating blocker arrays. */
export function officeMovementSegmentAvailableAroundCharacters(
  from: OfficePosition,
  to: OfficePosition,
  characters: ReadonlyArray<{ id: string; sprite: { x: number; y: number } }>,
  movingId: string,
): boolean {
  for (const character of characters) {
    if (character.id !== movingId && movementIntersectsCharacter(from, to, character.sprite.x, character.sprite.y)) {
      return false;
    }
  }
  return true;
}

/** Centers of the two decorative plant rows drawn into the fixed office floor. */
export function officeDecorationObstacles(height: number): OfficePosition[] {
  const obstacles: OfficePosition[] = [];
  for (let y = 222; y < height; y += 180) {
    obstacles.push({ x: 68, y }, { x: 952, y: y + 72 });
  }
  return obstacles;
}

/** Collision bounds are measured in the 1020px canvas coordinates of the pixel backdrop. */
export function officeRoomFurnitureObstacles(): OfficeObstacle[] {
  return [
    // Control-room desk and cabinet footprints.
    { x: 205, y: 110, halfWidth: 132, halfHeight: 76 },
    // The conference table; the two rows of meeting seats stay clear above and below it.
    { x: 548, y: 109, halfWidth: 112, halfHeight: 29 },
    // Server racks and their side cabinet.
    { x: 846, y: 82, halfWidth: 104, halfHeight: 72 },
    // Glass partitions between rooms.
    { x: 352, y: 95, halfWidth: 20, halfHeight: 95 },
    { x: 716, y: 95, halfWidth: 20, halfHeight: 95 },
    // The meeting room south wall leaves the centered doorway open.
    { x: 414, y: 185, halfWidth: 62, halfHeight: 17 },
    { x: 652, y: 185, halfWidth: 64, halfHeight: 17 },
  ];
}

export function officeCollisionObstacles(height: number, decorations = true): OfficeObstacle[] {
  return [
    ...officeRoomFurnitureObstacles(),
    ...(decorations ? officeDecorationObstacles(height) : []),
  ];
}

/** Keep saved furniture placements stable while giving new services a free desk. */
export function resolveOfficePositions(
  ids: string[],
  saved: Record<string, OfficePosition>,
  columns = 5,
  decorations = true,
): OfficePosition[] {
  return resolveOfficeLayout(ids, saved, columns, decorations).positions;
}

export function resolveOfficeLayout(
  ids: string[],
  saved: Record<string, OfficePosition>,
  columns = 5,
  decorations = true,
): { positions: OfficePosition[]; height: number; canvasHeight: number } {
  const baseHeight = officeWorkAreaHeight(ids.length, columns);
  const savedHeight = ids.reduce((maxHeight, id) => {
    const position = saved[id];
    if (!position || !Number.isFinite(position.x) || !Number.isFinite(position.y)
      || position.x < OFFICE_MIN_X || position.x > OFFICE_MAX_X || position.y < OFFICE_MIN_Y) return maxHeight;
    return Math.max(maxHeight, position.y + 48);
  }, baseHeight);
  let height = savedHeight;
  let obstacles = officeCollisionObstacles(height, decorations);
  const defaults = officeLayout(ids.length, columns);
  const placed = new Map<number, OfficePosition>();
  const occupied: OfficePosition[] = [];
  const available = (candidate: OfficePosition) => isOfficePositionAvailable(
    { x: candidate.x, y: candidate.y + 45 },
    occupied.map((position) => ({ x: position.x, y: position.y + 45 })),
    obstacles,
  );

  ids.forEach((id, index) => {
    const candidate = saved[id];
    if (candidate && isOfficePosition(candidate, height) && available(candidate)) {
      placed.set(index, candidate);
      occupied.push(candidate);
    }
  });

  ids.forEach((_id, index) => {
    if (placed.has(index)) return;
    const preferred = defaults[index];
    if (preferred && available(preferred)) {
      placed.set(index, preferred);
      occupied.push(preferred);
      return;
    }
    const rows = Math.ceil(ids.length / 5) + 2;
    for (let row = 0; row < rows && !placed.has(index); row++) {
      for (let col = 0; col < 7 && !placed.has(index); col++) {
        const candidate = { x: 70 + col * 140, y: OFFICE_MIN_Y + row * 126 };
        if (isOfficePosition(candidate, height) && available(candidate)) {
          placed.set(index, candidate);
          occupied.push(candidate);
        }
      }
    }
    for (let row = rows; !placed.has(index); row++) {
      const y = OFFICE_MIN_Y + row * 126;
      height = Math.max(height, y + 160);
      obstacles = officeCollisionObstacles(height, decorations);
      for (let col = 0; col < 7 && !placed.has(index); col++) {
        const candidate = { x: 70 + col * 140, y };
        if (isOfficePosition(candidate, height) && available(candidate)) {
          placed.set(index, candidate);
          occupied.push(candidate);
        }
      }
    }
  });
  return {
    positions: ids.map((_id, index) => placed.get(index) ?? defaults[index] ?? { x: 510, y: OFFICE_MIN_Y }),
    height,
    canvasHeight: height + OFFICE_LOUNGE_HEIGHT,
  };
}

/** Preserve the user's existing sequence and append newly registered services. */
export function completeOfficeOrder(ids: string[], savedOrder: string[]): string[] {
  const active = new Set(ids);
  const order = savedOrder.filter((id) => active.has(id));
  const ordered = new Set(order);
  return [...order, ...ids.filter((id) => !ordered.has(id))];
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

const OFFICE_LOUNGE_HEIGHT = 390;

export function officeWorkAreaHeight(count: number, columns = 5): number {
  const rows = Math.ceil(Math.max(0, count) / Math.max(1, columns));
  // Leave space after the last desk for both the service name and state label.
  return Math.max(510, 342 + rows * 126 + 40);
}

export function officeSceneHeight(count: number, columns = 5): number {
  return officeWorkAreaHeight(count, columns);
}

export function officeCanvasHeight(count: number, columns = 5): number {
  return officeSceneHeight(count, columns) + OFFICE_LOUNGE_HEIGHT;
}

export function officeLoungeObstacles(workAreaHeight: number): OfficeObstacle[] {
  const top = workAreaHeight + 34;
  return [
    { x: 380, y: top + 92, halfWidth: 112, halfHeight: 38 },
    { x: 640, y: top + 92, halfWidth: 112, halfHeight: 38 },
    { x: 510, y: top + 190, halfWidth: 56, halfHeight: 36 },
    { x: 315, y: top + 190, halfWidth: 46, halfHeight: 36 },
    { x: 705, y: top + 190, halfWidth: 46, halfHeight: 36 },
  ];
}

export function combineOfficeServices(services: Service[], characters: CharacterState[]): OfficeService[] {
  const byId = new Map(characters.map((character) => [character.service_id, character]));
  return services.map((service) => {
    const character = byId.get(service.id);
    return { service, character, state: officeState(service, character) };
  });
}
