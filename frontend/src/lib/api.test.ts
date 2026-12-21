import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("host history API resolution", () => {
  it("uses the raw minute bucket for one hour and keeps missing gauges null", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ points: [{ measured_at_utc: "2026-12-21T00:00:00Z", cpu_percent: null, memory_percent: 50, disk_percent: null, samples: 1 }] }), { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const points = await api.hostHistory("1h", 1024, 2048);
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("/host/metrics/history?");
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("bucket_seconds=60");
    expect(points[0]?.cpu_percent).toBeNull();
    expect(points[0]?.disk_percent).toBeNull();
  });

  it("uses the matching aggregate resolution and preserves missing sample counts", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [{ measured_at_utc: "2026-12-21T00:00:00Z", observed_samples: 3, missing_samples: 2, cpu_avg: 25, memory_avg_bytes: 512, disk_avg_bytes: null }] }), { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const points = await api.hostHistory("30d", 1024, 2048);
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("resolution=1h");
    expect(points[0]).toEqual({ measured_at_utc: "2026-12-21T00:00:00Z", cpu_percent: 25, memory_percent: 50, disk_percent: null, samples: 3, missing_samples: 2 });
  });
});
