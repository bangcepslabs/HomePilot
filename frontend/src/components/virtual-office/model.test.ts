import { describe, expect, it } from "vitest";
import type { CharacterState, Service } from "../../lib/api";
import { ambientOfficeFrame, automaticCharacterAppearances, characterFacingScale, combineOfficeServices, completeOfficeOrder, idleBreathingFrame, idleWalkFrame, isOfficePositionAvailable, nextAmbientJoinAt, officeCharacterBlockers, officeCharacterIsAwayFromDesk, officeCollisionObstacles, officeDecorationObstacles, officeLayout, officeLoungeObstacles, officeMeetingSeats, officeMovementSegmentAvailable, officeMovementSegmentAvailableAroundCharacters, officeSceneHeight, officeState, planOfficeDepartureRoute, planOfficeReturnRoute, planOfficeRoute, recoveryVisualState, resolveOfficeLayout, resolveOfficePositions, scheduleOfficeReturn, scheduleOfficeReturnBatch, serviceRole, shouldReturnToDesk, stateReturnFrame, statusSignalFrame, usesIdleAmbientMovement, walkingCharacterFrame, workingCharacterFrame, workingRoleFrame, type OfficeReturnReservation } from "./model";
import { safeDisplayName, useOfficePreferences } from "./officePreferences";

const service = (patch: Partial<Service> = {}): Service => ({
  id: "sample", name: "Sample", service_type: "APPLICATION", description: null, target_url: null,
  host_id: "local", adapter_type: "HTTP", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY",
  task_state: "IDLE", task_name: null, source: "HTTP", quality: "OBSERVED", last_observed_at: null,
  response_ms: null, error_type: null, last_success_at: null, last_failure_at: null,
  check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2, ...patch,
});
const character = (state: CharacterState["state"]): CharacterState => ({ service_id: "sample", state, reason: "API confirmed", observed_at: null, task_completed_at: null });

describe("virtual office status mapping", () => {
  it("maps recovery workflow states without inferring a service health state", () => {
    expect(recoveryVisualState("AWAITING_APPROVAL")).toBe("PENDING");
    expect(recoveryVisualState("RUNNING")).toBe("RUNNING");
    expect(recoveryVisualState("VERIFYING")).toBe("RUNNING");
    expect(recoveryVisualState("SUCCEEDED")).toBe("SUCCEEDED");
    expect(recoveryVisualState("FAILED")).toBe("FAILED");
    expect(recoveryVisualState("CIRCUIT_OPEN")).toBe("BLOCKED");
    expect(recoveryVisualState("UNKNOWN_OUTCOME")).toBe("UNKNOWN");
    expect(recoveryVisualState("SIMULATED")).toBe("SIMULATED");
    expect(recoveryVisualState("FUTURE_STATUS")).toBe("UNKNOWN");
    expect(recoveryVisualState(null)).toBeNull();
  });

  it("returns idle visitors to their desk for observed alerts, stale state, and recovery activity", () => {
    const meetingSeat = { x: 470, y: 70 };
    const workstation = { x: 146, y: 405 };
    expect(shouldReturnToDesk("WARNING", null, meetingSeat, workstation)).toBe(true);
    expect(shouldReturnToDesk("ERROR", null, meetingSeat, workstation)).toBe(true);
    expect(shouldReturnToDesk("UNKNOWN", null, meetingSeat, workstation)).toBe(true);
    expect(shouldReturnToDesk("IDLE", "PENDING", meetingSeat, workstation)).toBe(true);
    expect(shouldReturnToDesk("IDLE", "RUNNING", meetingSeat, workstation)).toBe(true);
    expect(shouldReturnToDesk("IDLE", null, meetingSeat, workstation)).toBe(false);
    expect(shouldReturnToDesk("WARNING", null, workstation, workstation)).toBe(false);
  });

  it("reserves decorative room visits for idle services without recovery activity", () => {
    expect(usesIdleAmbientMovement("IDLE", null)).toBe(true);
    for (const recovery of ["PENDING", "RUNNING", "SUCCEEDED", "FAILED", "BLOCKED", "UNKNOWN", "SIMULATED"] as const) {
      expect(usesIdleAmbientMovement("IDLE", recovery)).toBe(false);
    }
    expect(usesIdleAmbientMovement("WORKING", null)).toBe(false);
  });

  it("flips a sprite without replacing its fitted atlas scale", () => {
    expect(characterFacingScale(0.234375, 1)).toBe(0.234375);
    expect(characterFacingScale(0.234375, -1)).toBe(-0.234375);
  });

  it("adds subtle staggered breathing only to stationary idle poses", () => {
    const resting = idleBreathingFrame(0, 0);
    const later = idleBreathingFrame(1_100, 0);
    const otherCharacter = idleBreathingFrame(0, 1);
    expect(resting.scaleY).toBeGreaterThanOrEqual(0.992);
    expect(resting.scaleY).toBeLessThanOrEqual(1.008);
    expect(Math.abs(resting.bobY)).toBeLessThanOrEqual(0.45);
    expect(later).not.toEqual(resting);
    expect(otherCharacter).not.toEqual(resting);
    expect(idleBreathingFrame(0, 0)).toEqual(resting);
  });

  it("gives WARNING character status a subtle, deterministic motion", () => {
    const first = statusSignalFrame(400, 0, "WARNING");
    const later = statusSignalFrame(400, 1, "WARNING");
    expect(Math.abs(first.rotation)).toBeLessThanOrEqual(0.045);
    expect(Math.abs(first.x)).toBeLessThanOrEqual(1.25);
    expect(later).not.toEqual(first);
    expect(statusSignalFrame(400, 0, "WARNING")).toEqual(first);
  });

  it("settles the ERROR entry shake instead of animating indefinitely", () => {
    const entry = statusSignalFrame(0, 2, "ERROR");
    const settled = statusSignalFrame(2_500, 2, "ERROR");
    expect(Math.abs(entry.x)).toBeGreaterThan(0);
    expect(Math.abs(entry.rotation)).toBeLessThanOrEqual(0.06);
    expect(Math.abs(settled.x)).toBeLessThan(0.03);
    expect(Math.abs(settled.rotation)).toBeLessThan(0.001);
  });

  it("keeps ambient idle walks bounded, deterministic, and separate from work state", () => {
    expect(idleWalkFrame(0, 0)).toMatchObject({ x: 0, y: 0, walking: false });
    const step = idleWalkFrame(5_000, 0);
    expect(step.walking).toBe(true);
    expect(step.x).toBeGreaterThan(0);
    expect(step.x).toBeLessThan(28);
    expect(step.y).toBeLessThanOrEqual(0);
    expect(idleWalkFrame(7_000, 0)).toMatchObject({ x: 28, walking: false });
    expect(idleWalkFrame(9_000, 0)).toMatchObject({ x: 0, walking: true, facing: -1 });
    expect(idleWalkFrame(11_000, 0)).toMatchObject({ x: -28, walking: false });
    expect(idleWalkFrame(12_000, 0)).toMatchObject({ x: -28, walking: true });
    expect(idleWalkFrame(5_000, 0)).toEqual(idleWalkFrame(19_000, 0));
    expect(Math.abs(idleWalkFrame(5_000, 1).x - step.x)).toBeGreaterThan(0);
  });
  it("routes idle characters through the clear aisle to distinct meeting seats and back", () => {
    const home = { x: 146, y: 360 };
    expect(ambientOfficeFrame(0, 0, home, 5)).toMatchObject({ x: 146, y: 405, walking: true, inMeetingRoom: false });
    const halfway = ambientOfficeFrame(1_000, 0, home, 5);
    expect(halfway.walking).toBe(true);
    expect(halfway.y).toBeLessThan(405);
    expect(ambientOfficeFrame(2_000, 0, home, 5)).toMatchObject({ x: 470, y: 70, walking: false, inMeetingRoom: true });
    expect(ambientOfficeFrame(7_000, 1, home, 5).walking).toBe(true);
    expect(ambientOfficeFrame(6_000, 0, home, 5)).toMatchObject({ x: 146, y: 405, walking: false, inMeetingRoom: false });
    expect(ambientOfficeFrame(0, 1, { x: 328, y: 360 }, 5).x).toBe(328);
    expect(ambientOfficeFrame(40_000, 5, { x: 146, y: 486 }, 10).walking).toBe(true);
  });
  it("distributes ambient route time by distance instead of waypoint count", () => {
    const route = [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 90 }];
    const frame = ambientOfficeFrame(750, 0, { x: 0, y: 0 }, 1, false, route);
    expect(frame.x).toBe(10);
    expect(frame.y).toBeCloseTo(40, 6);
    expect(frame.walking).toBe(true);
  });
  it("eases a return route across its full length instead of restarting at each waypoint", () => {
    const route = [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 90 }];
    const frame = stateReturnFrame(650, { x: 0, y: 0 }, { x: 10, y: 90 }, 1_300, route);
    expect(frame.x).toBe(10);
    expect(frame.y).toBeCloseTo(40, 5);
    expect(frame.walking).toBe(true);
  });
  it("delays API-confirmed return motion until an independently phased ambient visitor clears", () => {
    for (const count of [5, 10, 30]) {
      const ids = Array.from({ length: count }, (_, index) => `crossing-${count}-${index}`);
      const layout = resolveOfficeLayout(ids, {});
      const desks = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
      const obstacles = officeCollisionObstacles(layout.height);
      const returner = 1;
      const visitor = 0;
      const returnFrom = officeMeetingSeats[returner]!;
      const returnRoute = planOfficeReturnRoute(returnFrom, desks[returner]!, desks, obstacles, layout.canvasHeight);
      expect(returnRoute, `return route for ${count}`).toBeDefined();
      const ambient = desks.flatMap((desk, index) => {
        if (index === returner) return [];
        const route = planOfficeDepartureRoute(
          desk, officeMeetingSeats[index % officeMeetingSeats.length]!, desks, obstacles, layout.canvasHeight,
        );
        expect(route, `ambient route ${index} for ${count}`).toBeDefined();
        return [{
          index,
          home: { x: desk.x, y: desk.y - 45 },
          serviceCount: count,
          elapsedAtRequest: index === visitor ? 0 : (index * 1_379) % 6_000,
          decorations: true,
          route,
        }];
      });
      if (count === 5) {
        const unscheduled = stateReturnFrame(800, returnFrom, desks[returner]!, 1_300, returnRoute);
        const conflictingAmbient = ambientOfficeFrame(800, visitor, ambient[0]!.home, count, true, ambient[0]!.route);
        expect(Math.abs(unscheduled.x - conflictingAmbient.x) < 60
          && Math.abs(unscheduled.y - conflictingAmbient.y) < 64).toBe(true);
      }

      const startAt = scheduleOfficeReturn(0, {
        from: returnFrom,
        workstation: desks[returner]!,
        route: returnRoute!,
        durationMs: 1_300,
      }, [], ambient);
      expect(startAt).toBeDefined();
      if (count === 5) expect(startAt).toBeGreaterThan(0);
      else expect(startAt, `safe start for ${count}`).toBeGreaterThanOrEqual(0);
      for (let time = 0; time <= startAt! + 1_300; time += 50) {
        const returning = stateReturnFrame(time - startAt!, returnFrom, desks[returner]!, 1_300, returnRoute);
        for (const reservation of ambient) {
          const visitorFrame = ambientOfficeFrame(
            reservation.elapsedAtRequest + time,
            reservation.index,
            reservation.home,
            reservation.serviceCount,
            reservation.decorations,
            reservation.route,
          );
          expect(Math.abs(returning.x - visitorFrame.x) >= 60 || Math.abs(returning.y - visitorFrame.y) >= 64,
            JSON.stringify({ count, time, startAt, returner, visitor: reservation.index, returning, visitorFrame })).toBe(true);
        }
      }
    }
  });
  it("aligns newly idle ambient visitors to the next shared route slot", () => {
    for (const count of [5, 10, 30]) {
      const layout = resolveOfficeLayout(Array.from({ length: count }, (_, index) => `ambient-${count}-${index}`), {});
      const desks = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
      const obstacles = officeCollisionObstacles(layout.height);
      const routes = desks.map((desk, index) => planOfficeDepartureRoute(
        desk, officeMeetingSeats[index % officeMeetingSeats.length]!, desks, obstacles, layout.height,
      ));
      const requestedAt = 5_300;
      const candidateIndex = Math.min(1, count - 1);
      const candidateJoinAt = nextAmbientJoinAt(requestedAt, 0, {
        index: candidateIndex,
        home: { x: desks[candidateIndex]!.x, y: desks[candidateIndex]!.y - 45 },
        serviceCount: count,
        decorations: true,
        route: routes[candidateIndex],
      });
      expect(candidateJoinAt).toBeGreaterThanOrEqual(requestedAt);
      expect((candidateJoinAt - candidateIndex * 7_000) % 40_000).toBe(0);

      for (let elapsed = 0; elapsed < candidateJoinAt + 8_000; elapsed += 50) {
        const frames = desks.map((desk, index) => {
          if (index === candidateIndex && elapsed < candidateJoinAt) {
            return { x: desk.x, y: desk.y, walking: false, inMeetingRoom: false };
          }
          return ambientOfficeFrame(elapsed, index, { x: desk.x, y: desk.y - 45 }, count, true, routes[index]);
        });
        const awayFromDesk = frames.filter((frame) => frame.walking || frame.inMeetingRoom);
        expect(awayFromDesk.length, JSON.stringify({ count, elapsed, awayFromDesk })).toBeLessThanOrEqual(1);
      }
    }
  });
  it("routes decorative idle visits to the lounge without changing observed state or overlapping visits", () => {
    for (const count of [5, 10, 30]) {
      const layout = resolveOfficeLayout(Array.from({ length: count }, (_, index) => `lounge-${count}-${index}`), {});
      const desks = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
      const obstacles = [...officeCollisionObstacles(layout.height), ...officeLoungeObstacles(layout.height)];
      const target = { x: 510, y: layout.height + 342 };
      const meetingRoutes = desks.map((desk, index) => {
        const meeting = officeMeetingSeats[index % officeMeetingSeats.length]!;
        return planOfficeDepartureRoute(desk, meeting, desks, officeCollisionObstacles(layout.height), layout.height) ?? [];
      });
      const routes = desks.map((desk) => {
        const route = planOfficeDepartureRoute(desk, target, desks, obstacles, layout.canvasHeight);
        expect(route).toBeDefined();
        return route ?? [];
      });
      for (const [index, route] of routes.entries()) {
        const group = Math.floor(index / 5);
        const slot = index % 5;
        const visitStart = group * 80_000 + slot * 7_000 + 40_000;
        for (let offset = 0; offset <= 6_000; offset += 50) {
          const frame = ambientOfficeFrame(visitStart + offset, index, { x: desks[index]!.x, y: desks[index]!.y - 45 }, count, true, route, route);
          expect(frame.inLoungeRoom).toBe(offset >= 1_500 && offset < 4_500);
          expect(frame.inMeetingRoom).toBe(false);
          expect(officeState(service({ task_state: "IDLE" }), character("IDLE"))).toBe("IDLE");
          expect(isOfficePositionAvailable(frame, [], obstacles)).toBe(true);
        }
      }

      const cycleMs = Math.max(1, Math.ceil(count / 5)) * 80_000;
      for (let elapsed = 0; elapsed < cycleMs; elapsed += 100) {
        const frames = desks.map((desk, index) => ambientOfficeFrame(
          elapsed,
          index,
          { x: desk.x, y: desk.y - 45 },
          count,
          true,
          meetingRoutes[index],
          routes[index],
        ));
        const awayFromDesk = frames.filter((frame) => frame.walking || frame.inMeetingRoom || frame.inLoungeRoom);
        expect(awayFromDesk.length, JSON.stringify({ count, elapsed, awayFromDesk })).toBeLessThanOrEqual(1);
      }
    }
  });
  it("keeps captions attached while a character rests in the lounge", () => {
    const frame = { x: 510, y: 1_200, walking: false, inMeetingRoom: false, inLoungeRoom: true };
    expect(officeCharacterIsAwayFromDesk(frame)).toBe(true);
    expect(officeCharacterIsAwayFromDesk({ ...frame, inLoungeRoom: false })).toBe(false);
  });
  it("returns an active character from the meeting route to its assigned workstation", () => {
    const meetingPosition = { x: 470, y: 70 };
    const workstation = { x: 146, y: 405 };
    expect(stateReturnFrame(0, meetingPosition, workstation)).toMatchObject({ x: 470, y: 70, walking: true });
    const approachingMeetingDoor = stateReturnFrame(260, meetingPosition, workstation);
    expect(approachingMeetingDoor.x).toBeGreaterThan(470);
    expect(approachingMeetingDoor.y).toBeLessThan(210);
    const openAisle = stateReturnFrame(520, meetingPosition, workstation);
    expect(openAisle.x).toBeGreaterThan(470);
    expect(openAisle.y).toBe(300);
    const midpoint = stateReturnFrame(650, meetingPosition, workstation);
    expect(midpoint.walking).toBe(true);
    expect(midpoint.x).not.toBe(meetingPosition.x);
    expect(stateReturnFrame(1_300, meetingPosition, workstation)).toMatchObject({ x: 146, y: 405, walking: false });
    expect(stateReturnFrame(3_000, meetingPosition, workstation)).toMatchObject({ x: 146, y: 405, walking: false });
  });
  it("keeps simultaneous returns from every meeting-seat pair from overlapping", () => {
    const desks = officeLayout(5).map(({ x, y }) => ({ x, y: y + 45 }));
    const obstacles = officeCollisionObstacles(900);

    for (let firstSeat = 0; firstSeat < officeMeetingSeats.length; firstSeat += 1) {
      for (let secondSeat = firstSeat + 1; secondSeat < officeMeetingSeats.length; secondSeat += 1) {
        const seatIndices = [firstSeat, secondSeat];
        const deskIndices = [0, 1];
        const starts = seatIndices.map((index) => officeMeetingSeats[index]!);
        const routes = starts.map((start, index) => {
          const occupiedSeats = starts.flatMap((position, otherIndex) =>
            otherIndex === index ? [] : [{ ...position, halfWidth: 60, halfHeight: 64 }],
          );
          return planOfficeReturnRoute(start, desks[deskIndices[index]!]!, desks, [...obstacles, ...occupiedSeats], 900);
        });
        expect(routes.every((route) => (route?.length ?? 0) >= 2), JSON.stringify({ seatIndices, routes })).toBe(true);
        const reservations: OfficeReturnReservation[] = [];
        const startTimes = starts.map((from, index) => {
          const workstation = desks[deskIndices[index]!]!;
          const route = routes[index]!;
          const startAt = scheduleOfficeReturn(0, { from, workstation, route, durationMs: 1_300 }, reservations);
          expect(startAt).toBeDefined();
          reservations.push({ startAt: startAt!, from, workstation, route, durationMs: 1_300 });
          return startAt!;
        });
        const lastFinish = Math.max(...reservations.map(({ startAt, durationMs }) => startAt + durationMs));

        for (let elapsed = 0; elapsed <= lastFinish; elapsed += 50) {
          const frames = starts.map((start, index) =>
            stateReturnFrame(elapsed - startTimes[index]!, start, desks[deskIndices[index]!]!, 1_300, routes[index]),
          );
          const dx = Math.abs(frames[0]!.x - frames[1]!.x);
          const dy = Math.abs(frames[0]!.y - frames[1]!.y);
          expect(dx >= 60 || dy >= 64, JSON.stringify({ seatIndices, elapsed, frames })).toBe(true);
        }
      }
    }
  });
  it("keeps one ambient return clear of peer characters in custom 5/10/30 layouts", () => {
    for (const count of [5, 10, 30]) {
      const ids = Array.from({ length: count }, (_, index) => `multi-return-${count}-${index}`);
      const saved = Object.fromEntries(ids.map((id, index) => [id, {
        x: 160 + (index % 5) * 170,
        y: 390 + Math.floor(index / 5) * 170,
      }]));
      const layout = resolveOfficeLayout(ids, saved);
      const desks = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
      const obstacles = officeCollisionObstacles(layout.height);
      const from = officeMeetingSeats[0]!;
      const workstation = desks[0]!;
      const occupiedStarts = desks.slice(1).map((position) => ({ ...position, halfWidth: 60, halfHeight: 64 }));
      const route = planOfficeReturnRoute(from, workstation, desks, [...obstacles, ...occupiedStarts], layout.canvasHeight);
      expect(route, JSON.stringify({ count, from, workstation })).toBeDefined();
      const candidate = { from, workstation, route: route ?? [], durationMs: 1_300 };
      const startAt = scheduleOfficeReturn(0, candidate, []);
      expect(startAt).toBeDefined();
      const reservation: OfficeReturnReservation = { ...candidate, startAt: startAt! };
      const endAt = reservation.startAt + reservation.durationMs;
      for (let time = 0; time <= endAt; time += 25) {
        const returning = time >= reservation.startAt
          ? stateReturnFrame(time - reservation.startAt, from, workstation, reservation.durationMs, reservation.route)
          : from;
        for (const waiting of desks.slice(1)) {
          expect(Math.abs(returning.x - waiting.x) >= 60 || Math.abs(returning.y - waiting.y) >= 64,
            JSON.stringify({ count, time, returning, waiting })).toBe(true);
        }
      }
    }
  });
  it("allows disjoint returns concurrently and delays only intersecting return paths", () => {
    const durationMs = 1_300;
    const stationaryRoute = (from: { x: number; y: number }, workstation: { x: number; y: number }) => [from, workstation];
    const left = { from: { x: 100, y: 100 }, workstation: { x: 100, y: 500 }, durationMs, route: stationaryRoute({ x: 100, y: 100 }, { x: 100, y: 500 }) };
    const right = { from: { x: 300, y: 100 }, workstation: { x: 300, y: 500 }, durationMs, route: stationaryRoute({ x: 300, y: 100 }, { x: 300, y: 500 }) };
    const firstStart = scheduleOfficeReturn(0, left, []);
    expect(firstStart).toBe(0);
    expect(scheduleOfficeReturn(0, right, [{ ...left, startAt: firstStart! }])).toBe(0);

    const crossing = { from: { x: 500, y: 100 }, workstation: { x: 100, y: 500 }, durationMs, route: stationaryRoute({ x: 500, y: 100 }, { x: 100, y: 500 }) };
    const existingCrossingPath: OfficeReturnReservation = { ...left, route: stationaryRoute({ x: 100, y: 100 }, { x: 500, y: 500 }), workstation: { x: 500, y: 500 }, startAt: 0 };
    const crossingStart = scheduleOfficeReturn(0, crossing, [existingCrossingPath]);
    expect(crossingStart).toBeDefined();
    expect(crossingStart).toBeGreaterThan(0);
    for (let elapsed = 0; elapsed <= crossingStart! + durationMs; elapsed += 10) {
      const firstFrame = stateReturnFrame(elapsed - existingCrossingPath.startAt, existingCrossingPath.from, existingCrossingPath.workstation, durationMs, existingCrossingPath.route);
      const secondFrame = stateReturnFrame(elapsed - crossingStart!, crossing.from, crossing.workstation, durationMs, crossing.route);
      expect(Math.abs(firstFrame.x - secondFrame.x) >= 60 || Math.abs(firstFrame.y - secondFrame.y) >= 64, JSON.stringify({ elapsed, firstFrame, secondFrame })).toBe(true);
    }

    const disjointReturns: OfficeReturnReservation[] = [];
    for (let index = 0; index < 30; index += 1) {
      const from = { x: 100 + (index % 5) * 180, y: 100 + Math.floor(index / 5) * 100 };
      const workstation = { x: from.x, y: from.y + 80 };
      const route = stationaryRoute(from, workstation);
      const startAt = scheduleOfficeReturn(0, { from, workstation, route, durationMs }, disjointReturns);
      expect(startAt, `disjoint route ${index} should not wait`).toBe(0);
      disjointReturns.push({ startAt: startAt!, from, workstation, route, durationMs });
    }
  });
  it("schedules layout-replanned return routes without overlapping crossing journeys", () => {
    const durationMs = 1_300;
    const candidates = [
      { from: { x: 100, y: 100 }, workstation: { x: 500, y: 500 }, route: [{ x: 100, y: 100 }, { x: 500, y: 500 }], durationMs },
      { from: { x: 500, y: 100 }, workstation: { x: 100, y: 500 }, route: [{ x: 500, y: 100 }, { x: 100, y: 500 }], durationMs },
      { from: { x: 800, y: 100 }, workstation: { x: 800, y: 500 }, route: [{ x: 800, y: 100 }, { x: 800, y: 500 }], durationMs },
    ];

    const planned = scheduleOfficeReturnBatch(0, candidates);
    expect(planned[0]?.startAt).toBe(0);
    expect(planned[1]?.startAt).toBeGreaterThan(0);
    expect(planned[2]?.startAt).toBe(0);

    const endAt = Math.max(...planned.map((reservation) => (reservation?.startAt ?? 0) + durationMs));
    for (let time = 0; time <= endAt; time += 10) {
      for (let left = 0; left < planned.length; left += 1) {
        const first = planned[left];
        if (!first) continue;
        const firstFrame = stateReturnFrame(time - first.startAt, first.from, first.workstation, durationMs, first.route);
        for (let right = left + 1; right < planned.length; right += 1) {
          const second = planned[right];
          if (!second) continue;
          const secondFrame = stateReturnFrame(time - second.startAt, second.from, second.workstation, durationMs, second.route);
          expect(
            Math.abs(firstFrame.x - secondFrame.x) >= 60 || Math.abs(firstFrame.y - secondFrame.y) >= 64,
            JSON.stringify({ time, left, right, firstFrame, secondFrame }),
          ).toBe(true);
        }
      }
    }
  });
  it("keeps every moving and waiting character separated during a 30-service layout replan", () => {
    const ids = Array.from({ length: 30 }, (_, index) => `layout-replan-${index}`);
    const oldLayout = resolveOfficeLayout(ids, {}, 5);
    const nextLayout = resolveOfficeLayout(ids, {}, 6);
    const oldDesks = oldLayout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
    const nextDesks = nextLayout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
    const fixedObstacles = officeCollisionObstacles(nextLayout.height);
    const routePlans = ids.flatMap((_id, index) => {
      const from = oldDesks[index]!;
      const workstation = nextDesks[index]!;
      const occupiedCharacters = oldDesks.flatMap((position, otherIndex) => otherIndex === index
        ? []
        : [{ ...position, halfWidth: 60, halfHeight: 64 }]);
      const route = planOfficeReturnRoute(
        from,
        workstation,
        nextDesks,
        [...fixedObstacles, ...occupiedCharacters],
        nextLayout.canvasHeight,
      );
      return route ? [{ index, candidate: { from, workstation, route, durationMs: 1_300 } }] : [];
    });

    expect(routePlans.length).toBeGreaterThan(0);
    const scheduled = scheduleOfficeReturnBatch(0, routePlans.map(({ candidate }) => candidate));
    const reservationsByIndex = new Map(routePlans.map(({ index }, routeIndex) => [index, scheduled[routeIndex]]));
    expect(scheduled.filter(Boolean).length).toBeGreaterThan(0);
    const endAt = Math.max(0, ...scheduled.flatMap((reservation) => reservation
      ? [reservation.startAt + reservation.durationMs]
      : []));
    for (let time = 0; time <= endAt; time += 25) {
      const frames = oldDesks.map((from, index) => {
        const reservation = reservationsByIndex.get(index);
        return reservation
          ? stateReturnFrame(time - reservation.startAt, from, reservation.workstation, reservation.durationMs, reservation.route)
          : from;
      });
      for (let left = 0; left < frames.length; left += 1) {
        for (let right = left + 1; right < frames.length; right += 1) {
          const first = frames[left]!;
          const second = frames[right]!;
          expect(
            Math.abs(first.x - second.x) >= 60 || Math.abs(first.y - second.y) >= 64,
            JSON.stringify({ time, left, right, first, second }),
          ).toBe(true);
        }
      }
    }
  });
  it("does not release a return route when no collision-free start exists", () => {
    const from = { x: 200, y: 400 };
    const workstation = { x: 200, y: 500 };
    const startAt = scheduleOfficeReturn(0, {
      from,
      workstation,
      route: [from, workstation],
      durationMs: 1_300,
    }, [], [{
      index: 0,
      home: { x: from.x, y: from.y - 45 },
      serviceCount: 1,
      elapsedAtRequest: 0,
      decorations: false,
      route: [],
    }]);

    expect(startAt).toBeUndefined();
  });
  it("allocates state-return travel time by route distance instead of waypoint count", () => {
    const frame = stateReturnFrame(600, { x: 470, y: 70 }, { x: 146, y: 405 });

    // The first doorway and aisle legs are much shorter than the long aisle walk.
    // At this eased progress the character should have reached the open aisle.
    expect(frame.y).toBeGreaterThan(280);
    expect(frame.walking).toBe(true);
  });
  it("recomputes cached route geometry after an in-place layout edit", () => {
    const from = { x: 100, y: 100 };
    const workstation = { x: 300, y: 100 };
    const route = [from, { x: 100, y: 300 }, workstation];
    const before = stateReturnFrame(650, from, workstation, 1_300, route);

    route[1]!.x = 300;
    const after = stateReturnFrame(650, from, workstation, 1_300, route);

    expect(after).not.toEqual(before);
    expect(after.x).toBeGreaterThan(before.x);
  });
  it("keeps state-return samples outside fixed room furniture and plants for all 30 default desks", () => {
    const desks = officeLayout(30).map(({ x, y }) => ({ x, y: y + 45 }));
    const obstacles = officeCollisionObstacles(officeSceneHeight(30));
    for (const home of desks) {
      for (const from of officeMeetingSeats) {
        const route = planOfficeReturnRoute(from, home, desks, obstacles, officeSceneHeight(30));
        expect(route, JSON.stringify({ from, home })).toBeDefined();
        for (let elapsed = 0; elapsed <= 1_300; elapsed += 50) {
          const frame = stateReturnFrame(elapsed, from, home, 1_300, route);
          expect(
            isOfficePositionAvailable(frame, [], obstacles),
            JSON.stringify({ elapsed, from, home, frame }),
          ).toBe(true);
        }
      }
    }
  });
  it("plans state-return paths around room furniture, desk footprints, and decor for all default desks", () => {
    const desks = officeLayout(30).map(({ x, y }) => ({ x, y: y + 45 }));
    const obstacles = officeCollisionObstacles(officeSceneHeight(30));
    for (const home of desks) for (const from of officeMeetingSeats) {
      const route = planOfficeReturnRoute(from, home, desks, obstacles, officeSceneHeight(30));
      expect(route, JSON.stringify({ from, home })).toBeDefined();
      expect(route?.[0]).toEqual(from);
      expect(route?.at(-1)).toEqual(home);
      const others = desks.filter((desk) => desk !== home && !(desk.x === home.x && desk.y === home.y));
      for (let elapsed = 0; elapsed <= 1_300; elapsed += 25) {
        const frame = stateReturnFrame(elapsed, from, home, 1_300, route);
        if (elapsed < 1_300) {
          const clearOfFurniture = others.every((desk) => Math.abs(frame.x - desk.x) >= 72 || frame.y < desk.y - 32 || frame.y > desk.y + 56);
          expect(clearOfFurniture && isOfficePositionAvailable(frame, [], obstacles), JSON.stringify({ elapsed, from, home, frame })).toBe(true);
        }
      }
    }
  });
  it("keeps meeting routes clear for custom saved layouts at 5, 10, and 30 services", () => {
    for (const count of [5, 10, 30]) {
      const ids = Array.from({ length: count }, (_, index) => `custom-${count}-${index}`);
      const saved = Object.fromEntries(ids.map((id, index) => [id, {
        x: [180, 510, 840][index % 3]!,
        y: 390 + Math.floor(index / 3) * 180,
      }]));
      const layout = resolveOfficeLayout(ids, saved);
      const desks = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
      const obstacles = officeCollisionObstacles(layout.height);

      expect(layout.positions).toEqual(ids.map((id) => saved[id]));
      for (let index = 0; index < desks.length; index += 1) {
        const desk = desks[index]!;
        const seat = officeMeetingSeats[index % officeMeetingSeats.length]!;
        const route = planOfficeDepartureRoute(desk, seat, desks, obstacles, layout.height);
        expect(route, JSON.stringify({ count, desk, seat })).toBeDefined();
        const home = { x: layout.positions[index]!.x, y: layout.positions[index]!.y };
        const others = desks.filter((_candidate, otherIndex) => otherIndex !== index);
        const outboundStart = index * 7_000;
        for (let offset = 0; offset <= 1_500; offset += 50) {
          for (const elapsed of [outboundStart + offset, outboundStart + 4_500 + offset]) {
            const frame = ambientOfficeFrame(elapsed, index, home, count, true, route);
            const clearOfFurniture = others.every((other) => Math.abs(frame.x - other.x) >= 72 || frame.y < other.y - 32 || frame.y > other.y + 56);
            expect(clearOfFurniture && isOfficePositionAvailable(frame, [], obstacles), JSON.stringify({ count, index, elapsed, frame })).toBe(true);
          }
        }
        const returnRoute = planOfficeReturnRoute(seat, desk, desks, obstacles, layout.height);
        expect(returnRoute, JSON.stringify({ count, desk, seat, direction: "return" })).toBeDefined();
        for (let elapsed = 0; elapsed < 1_300; elapsed += 50) {
          const frame = stateReturnFrame(elapsed, seat, home, 1_300, returnRoute);
          const clearOfFurniture = others.every((other) => Math.abs(frame.x - other.x) >= 72 || frame.y < other.y - 32 || frame.y > other.y + 56);
          expect(clearOfFurniture && isOfficePositionAvailable(frame, [], obstacles), JSON.stringify({ count, index, elapsed, frame, direction: "return" })).toBe(true);
        }
      }
    }
  });
  it("routes idle meeting visits through clear paths and leaves each desk from its chair aisle", () => {
    const desks = officeLayout(30).map(({ x, y }) => ({ x, y: y + 45 }));
    const obstacles = officeCollisionObstacles(officeSceneHeight(30));
    for (const desk of desks) for (let seatIndex = 0; seatIndex < officeMeetingSeats.length; seatIndex += 1) {
      const seat = officeMeetingSeats[seatIndex]!;
      const route = planOfficeDepartureRoute(desk, seat, desks, obstacles, officeSceneHeight(30));
      expect(route, JSON.stringify({ desk, seat })).toBeDefined();
      const frameHome = { x: desk.x, y: desk.y - 45 };
      const outboundStart = seatIndex * 7_000;
      const returnStart = outboundStart + 4_500;
      const others = desks.filter((candidate) => candidate !== desk);
      for (let offset = 0; offset <= 1_500; offset += 25) {
        for (const elapsed of [outboundStart + offset, returnStart + offset]) {
          const frame = ambientOfficeFrame(elapsed, seatIndex, frameHome, 5, true, route);
          const clearOfFurniture = others.every((other) => Math.abs(frame.x - other.x) >= 72 || frame.y < other.y - 32 || frame.y > other.y + 56);
          expect(clearOfFurniture && isOfficePositionAvailable(frame, [], obstacles), JSON.stringify({ elapsed, desk, seat, frame })).toBe(true);
        }
      }
    }
  });
  it("rejects a desk exit whose swept path crosses a narrow furniture obstacle", () => {
    const home = { x: 200, y: 400 };
    const route = planOfficeDepartureRoute(
      home,
      { x: 600, y: 320 },
      [home],
      [{ x: 236, y: 400, halfWidth: 4, halfHeight: 12 }],
      900,
    );

    expect(route).toBeDefined();
    expect(route?.[1]?.x).toBeLessThan(home.x);
  });
  it("routes around a narrow obstacle between two clear grid waypoints", () => {
    const route = planOfficeDepartureRoute(
      { x: 200, y: 400 },
      { x: 600, y: 400 },
      [{ x: 200, y: 400 }],
      [{ x: 280, y: 400, halfWidth: 2, halfHeight: 4 }],
      900,
    );

    expect(route).toBeDefined();
    for (let segment = 1; segment < (route?.length ?? 0); segment += 1) {
      const from = route![segment - 1]!;
      const to = route![segment]!;
      const steps = Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / 2);
      for (let index = 1; index < steps; index += 1) {
        const progress = index / steps;
        const x = from.x + (to.x - from.x) * progress;
        const y = from.y + (to.y - from.y) * progress;
        expect(Math.abs(x - 280) >= 6 || Math.abs(y - 400) >= 8).toBe(true);
      }
    }
  });
  it("does not let endpoint connectors sweep through a narrow obstacle", () => {
    const route = planOfficeRoute(
      { x: 200, y: 400 },
      { x: 600, y: 400 },
      [],
      [{ x: 204, y: 400, halfWidth: 0, halfHeight: 0 }],
      900,
    );

    expect(route).toBeDefined();
    for (let segment = 1; segment < (route?.length ?? 0); segment += 1) {
      const from = route![segment - 1]!;
      const to = route![segment]!;
      const steps = Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / 2);
      for (let index = 1; index < steps; index += 1) {
        const progress = index / steps;
        const x = from.x + (to.x - from.x) * progress;
        const y = from.y + (to.y - from.y) * progress;
        expect(Math.abs(x - 204) >= 4 || Math.abs(y - 400) >= 4).toBe(true);
      }
    }
  });
  it("does not append a return-to-desk segment through furniture", () => {
    const home = { x: 200, y: 400 };
    const obstacle = { x: 232, y: 400, halfWidth: 2, halfHeight: 4 };
    const route = planOfficeReturnRoute({ x: 600, y: 400 }, home, [home], [obstacle], 900);

    expect(route).toBeDefined();
    for (let segment = 1; segment < (route?.length ?? 0); segment += 1) {
      const from = route![segment - 1]!;
      const to = route![segment]!;
      const steps = Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / 2);
      for (let index = 1; index < steps; index += 1) {
        const progress = index / steps;
        const x = from.x + (to.x - from.x) * progress;
        const y = from.y + (to.y - from.y) * progress;
        expect(Math.abs(x - obstacle.x) >= obstacle.halfWidth + 4
          || Math.abs(y - obstacle.y) >= obstacle.halfHeight + 4).toBe(true);
      }
    }
  });
  it("allows at most one idle meeting visitor away from a desk at once", () => {
    for (const count of [5, 10, 30]) {
      const layout = resolveOfficeLayout(Array.from({ length: count }, (_, index) => `meeting-${index}`), {});
      const desks = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));
      const obstacles = officeCollisionObstacles(layout.height);
      const routes = desks.map((desk, index) => planOfficeDepartureRoute(
        desk,
        officeMeetingSeats[index % officeMeetingSeats.length]!,
        desks,
        obstacles,
        layout.height,
      ));
      const cycleMs = Math.max(1, Math.ceil(count / 5)) * 40_000;
      for (let elapsed = 0; elapsed < cycleMs * 2; elapsed += 100) {
        const frames = desks.map((desk, index) => ambientOfficeFrame(
          elapsed,
          index,
          { x: desk.x, y: desk.y - 45 },
          count,
          true,
          routes[index],
        ));
        const activeVisitors = frames.filter((frame) => frame.walking || frame.inMeetingRoom);
        expect(activeVisitors.length, JSON.stringify({ count, elapsed, activeVisitors })).toBeLessThanOrEqual(1);
        const visitorIndex = frames.findIndex((frame) => frame.walking || frame.inMeetingRoom);
        if (visitorIndex >= 0) {
          const visitor = frames[visitorIndex]!;
          for (let otherIndex = 0; otherIndex < frames.length; otherIndex += 1) {
            if (otherIndex === visitorIndex) continue;
            const other = frames[otherIndex]!;
            const spritesOverlap = Math.abs(visitor.x - other.x) < 60 && Math.abs(visitor.y - other.y) < 64;
            expect(spritesOverlap, JSON.stringify({ count, elapsed, visitorIndex, otherIndex, visitor, other })).toBe(false);
          }
        }
      }
    }
  });
  it("uses only API character state and never infers work from a running service", () => {
    expect(officeState(service({ execution_state: "RUNNING", task_state: "UNKNOWN" }))).toBe("UNKNOWN");
    expect(officeState(service(), character("WORKING"))).toBe("WORKING");
    expect(officeState(service(), character("IDLE"))).toBe("IDLE");
  });
  it("varies confirmed work motion by saved role without changing the observed state", () => {
    const roles = ["operator", "engineer", "analyst", "archivist", "coordinator"] as const;
    const frames = roles.map((role) => workingRoleFrame(900, 2, role));
    expect(new Set(frames.map((frame) => `${frame.x}:${frame.y}:${frame.rotation}`)).size).toBe(roles.length);
    expect(frames.every((frame) => Math.abs(frame.x) <= 2.4 && Math.abs(frame.y) <= 2.2 && Math.abs(frame.rotation) <= 0.075)).toBe(true);
    expect(frames.some((frame) => frame.scaleY !== 1)).toBe(true);
    expect(frames[0]?.x).not.toBeCloseTo(frames[4]?.x ?? 0, 3);
    expect(officeState(service({ execution_state: "RUNNING", task_state: "UNKNOWN" }))).toBe("UNKNOWN");
  });
  it("changes work poses slowly and staggers characters without changing task state", () => {
    expect(workingCharacterFrame(0, 0)).toBe(0);
    expect(workingCharacterFrame(399, 0)).toBe(0);
    expect(workingCharacterFrame(400, 0)).toBe(1);
    expect(workingCharacterFrame(900, 0)).toBe(1);
    expect(workingCharacterFrame(1_599, 0)).toBe(1);
    expect(workingCharacterFrame(1_600, 0)).toBe(0);
    expect(workingCharacterFrame(1_700, 0)).toBe(0);
    expect(workingCharacterFrame(900, 0)).not.toBe(workingCharacterFrame(900, 4));
    expect(workingCharacterFrame(2_400, 0)).toBe(workingCharacterFrame(0, 0));
    for (let index = 0; index < 30; index += 1) {
      const frames = new Set(Array.from({ length: 48 }, (_, slot) => workingCharacterFrame(slot * 50, index)));
      expect(frames, `character ${index} should alternate both work poses`).toEqual(new Set([0, 1]));
    }
    expect(officeState(service({ execution_state: "RUNNING", task_state: "UNKNOWN" }))).toBe("UNKNOWN");
  });
  it("clears stale task animation and keeps health separate", () => {
    expect(officeState(service({ health_state: "STALE" }), character("WORKING"))).toBe("UNKNOWN");
  });
  it("joins only registered services and lays out the requested slots", () => {
    const joined = combineOfficeServices([service()], [character("SUCCESS"), { ...character("ERROR"), service_id: "unregistered" }]);
    expect(joined).toHaveLength(1);
    expect(joined[0]?.state).toBe("SUCCESS");
    expect(officeLayout(1)[0]).toEqual({ index: 0, x: 510, y: 360 });
    expect(officeLayout(2).map(({ x }) => x)).toEqual([419, 601]);
    expect(officeLayout(30)).toHaveLength(30);
    expect(officeLayout(30)[29]).toEqual({ index: 29, x: 874, y: 990 });
    expect(officeSceneHeight(1)).toBe(510);
    expect(officeSceneHeight(5)).toBe(510);
    expect(officeSceneHeight(10)).toBe(634);
    expect(officeSceneHeight(30)).toBe(1138);
  });
  it("preserves valid saved desks and assigns non-overlapping spaces to added services", () => {
    const saved = { alpha: { x: 510, y: 360 }, beta: { x: 510, y: 360 } };
    const positions = resolveOfficePositions(["alpha", "beta", "gamma"], saved);
    expect(positions[0]).toEqual(saved.alpha);
    expect(new Set(positions.map(({ x, y }) => `${x}:${y}`)).size).toBe(3);
    expect(positions.every((position, index) => isOfficePositionAvailable(position, positions.slice(0, index)))).toBe(true);
    expect(positions[2]).toBeDefined();
  });
  it("appends newly registered services without reshuffling saved desks or ignoring column settings", () => {
    for (const count of [5, 10, 30]) {
      const originalIds = Array.from({ length: count }, (_, index) => `service-${index}`);
      const initialOrder = completeOfficeOrder(originalIds, []);
      const initialLayout = resolveOfficeLayout(initialOrder, {}, 3);
      const newServiceFirstInApiOrder = ["new-service", ...[...originalIds].reverse()];
      const updatedOrder = completeOfficeOrder(newServiceFirstInApiOrder, initialOrder);
      const updatedLayout = resolveOfficeLayout(updatedOrder, {}, 3);

      expect(updatedOrder).toEqual([...originalIds, "new-service"]);
      expect(updatedLayout.positions.slice(0, count)).toEqual(initialLayout.positions);
      expect(updatedLayout.positions.every((position, index) => isOfficePositionAvailable(
        { x: position.x, y: position.y + 45 },
        updatedLayout.positions.slice(0, index).map((other) => ({ x: other.x, y: other.y + 45 })),
        officeCollisionObstacles(updatedLayout.height),
      )), `${count} services: automatic allocation collision`).toBe(true);
    }
  });
  it("extends the floor for dense saved layouts instead of overlapping new services", () => {
    const ids = Array.from({ length: 30 }, (_, index) => `service-${index}`);
    const saved = Object.fromEntries(ids.slice(0, 16).map((id, index) => [id, {
      x: [140, 420, 700, 910][index % 4]!,
      y: [412, 620, 828, 1036][Math.floor(index / 4)]!,
    }]));

    const layout = resolveOfficeLayout(ids, saved);
    const savedLayout = Object.fromEntries(ids.map((id, index) => [id, layout.positions[index]!]));
    const restoredLayout = resolveOfficeLayout(ids, savedLayout);

    expect(layout.height).toBeGreaterThan(officeSceneHeight(ids.length));
    expect(layout.positions.every((position, index) => isOfficePositionAvailable(position, layout.positions.slice(0, index)))).toBe(true);
    expect(restoredLayout.positions).toEqual(layout.positions);
    expect(restoredLayout.height).toBeGreaterThanOrEqual(Math.max(...restoredLayout.positions.map((position) => position.y + 48)));
  });
  it("keeps randomized saved office layouts collision-free across service and column counts", () => {
    let seed = 0x51f15e;
    const random = (max: number) => {
      seed = (seed * 1_664_525 + 1_013_904_223) >>> 0;
      return seed % max;
    };
    const xChoices = [64, 140, 205, 280, 350, 420, 500, 548, 640, 700, 846, 910, 956];

    for (let scenario = 0; scenario < 36; scenario += 1) {
      const count = [1, 5, 10, 30][scenario % 4]!;
      const columns = [3, 4, 5][scenario % 3]!;
      const decorations = scenario % 2 === 0;
      const ids = Array.from({ length: count }, (_, index) => `layout-${scenario}-${index}`);
      const saved = Object.fromEntries(ids.map((id) => [id, {
        x: xChoices[random(xChoices.length)]!,
        y: 360 + random(18) * 126,
      }]));
      const layout = resolveOfficeLayout(ids, saved, columns, decorations);
      const obstacles = officeCollisionObstacles(layout.height, decorations);
      const anchors = layout.positions.map(({ x, y }) => ({ x, y: y + 45 }));

      expect(layout.positions, `scenario ${scenario} should place every service`).toHaveLength(count);
      expect(layout.positions.every(({ x, y }) => (
        Number.isFinite(x) && Number.isFinite(y)
        && x >= 64 && x <= 956
        && y >= 360 && y <= layout.height - 48
      )), `scenario ${scenario} should keep all positions inside scene bounds`).toBe(true);
      expect(anchors.every((position, index) => isOfficePositionAvailable(
        position,
        anchors.slice(0, index),
        obstacles,
      )), `scenario ${scenario} should avoid other characters and furniture`).toBe(true);
    }
  });
  it("keeps saved and edited character positions clear of fixed decorative plants", () => {
    const obstacle = { x: 68, y: 402 };
    expect(officeDecorationObstacles(600)).toContainEqual(obstacle);
    expect(isOfficePositionAvailable({ x: 68, y: 405 }, [], [obstacle])).toBe(false);
    const blocked = resolveOfficeLayout(["service"], { service: { x: 68, y: 360 } });
    expect(blocked.positions[0]).not.toEqual({ x: 68, y: 360 });
    expect(isOfficePositionAvailable({ x: blocked.positions[0]!.x, y: blocked.positions[0]!.y + 45 }, [], officeDecorationObstacles(blocked.height))).toBe(true);
    const intentional = resolveOfficeLayout(["service"], { service: { x: 68, y: 360 } }, 5, false);
    expect(intentional.positions[0]).toEqual({ x: 68, y: 360 });
  });
  it("blocks fixed room furniture while leaving the meeting seats reachable", () => {
    const obstacles = officeCollisionObstacles(1_000, false);
    expect(isOfficePositionAvailable({ x: 548, y: 109 }, [], obstacles)).toBe(false);
    expect(isOfficePositionAvailable(officeMeetingSeats[0]!, [], obstacles)).toBe(true);
    expect(isOfficePositionAvailable(officeMeetingSeats[3]!, [], obstacles)).toBe(true);
    expect(isOfficePositionAvailable({ x: 846, y: 82 }, [], obstacles)).toBe(false);
    expect(isOfficePositionAvailable({ x: 205, y: 110 }, [], obstacles)).toBe(false);
  });
  it("keeps vertically adjacent workstation furniture outside the desk and chair footprint", () => {
    const occupied = [{ x: 400, y: 400 }];
    expect(isOfficePositionAvailable({ x: 400, y: 500 }, occupied)).toBe(false);
    expect(isOfficePositionAvailable({ x: 400, y: 508 }, occupied)).toBe(true);
    const defaultRows = officeLayout(10).map(({ x, y }) => ({ x, y: y + 45 }));
    expect(defaultRows.every((position, index) => isOfficePositionAvailable(position, defaultRows.slice(0, index)))).toBe(true);
  });
  it("routes the decorative meeting walk around fixed plant rows", () => {
    for (const home of [{ x: 68, y: 640 }, { x: 952, y: 720 }]) {
      for (const elapsed of [...Array.from({ length: 16 }, (_, step) => step * 100), ...Array.from({ length: 16 }, (_, step) => 4500 + step * 100)]) {
        const frame = ambientOfficeFrame(elapsed, 0, home, 5);
        expect(isOfficePositionAvailable(frame, [], officeDecorationObstacles(1100)), `${JSON.stringify({ home, elapsed, frame })}`).toBe(true);
      }
    }
  });
  it("keeps a character in place when a planned meeting route is unavailable", () => {
    const home = { x: 510, y: 405 };
    for (const elapsed of [0, 1_500, 4_000, 7_000]) {
      expect(ambientOfficeFrame(elapsed, 0, home, 5, true, [])).toMatchObject({
        x: home.x,
        y: home.y + 45,
        walking: false,
        inMeetingRoom: false,
      });
    }
  });
  it("keeps a returning character in place when no safe route is available", () => {
    const from = { x: 470, y: 70 };
    for (const elapsed of [0, 500, 1_300, 5_000]) {
      expect(stateReturnFrame(elapsed, from, { x: 146, y: 405 }, 1_300, [])).toMatchObject({
        ...from,
        walking: false,
      });
    }
  });
  it("uses stable identifiers for named service roles", () => {
    expect(serviceRole(service({ id: "blogpilot-prod" }))).toBe("콘텐츠 작가");
    expect(serviceRole(service({ id: "homepilot-main" }))).toBe("관제실 관리자");
    expect(serviceRole(service({ id: "publichub-main" }))).toBe("데이터 분석가");
    expect(serviceRole(service({ id: "immich-main" }))).toBe("사진 관리자");
    expect(serviceRole(service({ id: "docker-collector" }))).toBe("서버 엔지니어");
    expect(serviceRole(service({ id: "custom" }))).toBe("기본 캐릭터");
  });
  it("alternates unique walking frames at a stable cadence", () => {
    expect(walkingCharacterFrame(0, 0)).toBe(0);
    expect(walkingCharacterFrame(180, 0)).toBe(1);
    expect(walkingCharacterFrame(360, 0)).toBe(0);
    expect(walkingCharacterFrame(180, 1)).toBe(0);
    expect(walkingCharacterFrame(360, 1)).toBe(1);
  });
  it("assigns distinct stable default appearances to up to 30 service identities", () => {
    const ids = Array.from({ length: 30 }, (_, index) => `service-${index.toString().padStart(2, "0")}`);
    const first = automaticCharacterAppearances(ids);
    const reversed = automaticCharacterAppearances([...ids].reverse());
    expect(new Set(first.values()).size).toBe(30);
    expect([...first.entries()]).toEqual([...reversed.entries()]);
    expect([...first.values()].every((appearance) => appearance >= 0 && appearance < 30)).toBe(true);
  });
  it("uses the current rendered position of other characters while editing a layout", () => {
    const rendered = [
      { id: "meeting-visitor", position: { x: 470, y: 115 } },
      { id: "other-visitor", position: { x: 530, y: 115 } },
      { id: "working-at-desk", position: { x: 870, y: 540 } },
    ];
    const blockers = officeCharacterBlockers("meeting-visitor", rendered);
    expect(blockers).toEqual([{ x: 530, y: 115 }, { x: 870, y: 540 }]);
    expect(isOfficePositionAvailable({ x: 530, y: 115 }, blockers)).toBe(false);
    expect(isOfficePositionAvailable({ x: 672, y: 115 }, blockers)).toBe(true);
  });
  it("rejects a movement segment that passes through another character even when its endpoint is clear", () => {
    const blocker = [{ x: 470, y: 500 }];
    expect(isOfficePositionAvailable({ x: 300, y: 500 }, blocker)).toBe(true);
    expect(isOfficePositionAvailable({ x: 640, y: 500 }, blocker)).toBe(true);
    expect(officeMovementSegmentAvailable({ x: 300, y: 500 }, { x: 640, y: 500 }, blocker)).toBe(false);
    expect(officeMovementSegmentAvailable({ x: 300, y: 500 }, { x: 300, y: 680 }, blocker)).toBe(true);
    expect(officeMovementSegmentAvailable({ x: 650, y: 70 }, { x: 530, y: 70 }, [{ x: 470, y: 70 }])).toBe(true);
  });
  it("checks live character positions without allocating a blockers projection", () => {
    const characters = [
      { id: "moving", sprite: { x: 300, y: 500 } },
      { id: "blocker", sprite: { x: 470, y: 500 } },
    ];
    expect(officeMovementSegmentAvailableAroundCharacters(
      { x: 300, y: 500 }, { x: 640, y: 500 }, characters, "moving",
    )).toBe(false);
    expect(officeMovementSegmentAvailableAroundCharacters(
      { x: 300, y: 500 }, { x: 300, y: 680 }, characters, "moving",
    )).toBe(true);
    characters[1]!.sprite.x = 800;
    expect(officeMovementSegmentAvailableAroundCharacters(
      { x: 300, y: 500 }, { x: 640, y: 500 }, characters, "moving",
    )).toBe(true);
  });
  it("keeps local display names separate and bounded", () => {
    expect(safeDisplayName("<img>  Server  ", "Fallback")).toBe("img  Server");
    expect(safeDisplayName("   ", "Service name")).toBe("Service name");
    expect(safeDisplayName("x".repeat(80), "fallback")).toHaveLength(32);
  });
  it("supports automatic appearance and limits manual selection to 30 bundled variants", () => {
    const store = useOfficePreferences.getState();
    expect(store.getCharacter("sprite-auto", "Sprite").palette).toBe(-1);
    store.saveCharacter("sprite-test", { name: "Sprite", role: "engineer", palette: 35, bubble: true, animation: true });
    expect(useOfficePreferences.getState().getCharacter("sprite-test", "Sprite").palette).toBe(29);
    useOfficePreferences.getState().reset();
  });
});
