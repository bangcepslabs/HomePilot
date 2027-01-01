import { describe, expect, it } from "vitest";
import { bytes, compactDuration, eventTypeLabel, percent, when } from "./format";

describe("display formatting", () => {
  it("keeps missing measurements explicit instead of converting them to zero", () => {
    expect(bytes(null)).toBe("확인 불가");
    expect(percent(undefined)).toBe("확인 불가");
    expect(compactDuration(null)).toBe("확인 불가");
  });

  it("formats resource sizes and elapsed time", () => {
    expect(bytes(2_621_440)).toBe("2.5 MB");
    expect(percent(42.26)).toBe("42.3%");
    expect(compactDuration(90_061)).toBe("1일 1시간");
  });

  it("renders valid timestamps in Seoul time and invalid input safely", () => {
    expect(when("2026-12-21T00:00:00Z")).toContain("오전");
    expect(when("invalid")).toBe("시간 정보 없음");
    expect(when(null)).toBe("관측 기록 없음");
  });

  it("localizes known service events and keeps unknown types visible", () => {
    expect(eventTypeLabel("SERVICE_RECOVERED")).toBe("서비스 복구 확인");
    expect(eventTypeLabel("DATA_STALE")).toBe("관측 데이터 오래됨");
    expect(eventTypeLabel("SERVICE_DISCOVERED")).toBe("서비스 발견 후보");
    expect(eventTypeLabel("FUTURE_EVENT")).toBe("FUTURE_EVENT");
    expect(eventTypeLabel("toString")).toBe("toString");
    expect(eventTypeLabel(null)).toBe("이벤트 유형 확인 불가");
  });
});
