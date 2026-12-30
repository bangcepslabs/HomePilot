import { describe, expect, it } from "vitest";
import { workerTimelineBuckets } from "./workerTimeline";
import type { WorkerHealthHistoryEntry } from "./api";

const sample = (status: string, sampledAt: string): WorkerHealthHistoryEntry => ({
  worker_name: "host_metrics_collector",
  status,
  sampled_at_utc: sampledAt,
  heartbeat_at_utc: sampledAt,
});

describe("workerTimelineBuckets", () => {
  it("keeps empty time windows visible and chooses the latest sample in each window", () => {
    const buckets = workerTimelineBuckets(
      [
        sample("STALE", "2026-12-30T00:01:00Z"),
        sample("HEALTHY", "2026-12-30T00:08:00Z"),
        sample("STALE", "2026-12-30T00:41:00Z"),
      ],
      "2026-12-30T00:00:00Z",
      "2026-12-30T01:00:00Z",
      3,
    );

    expect(buckets).toHaveLength(3);
    expect(buckets.map(({ status }) => status)).toEqual(["HEALTHY", null, "STALE"]);
    expect(buckets[0]?.sampleAt?.toISOString()).toBe("2026-12-30T00:08:00.000Z");
  });

  it("returns no timeline for invalid or reversed ranges", () => {
    expect(workerTimelineBuckets([], "bad", "2026-12-30T01:00:00Z")).toEqual([]);
    expect(workerTimelineBuckets([], "2026-12-30T01:00:00Z", "2026-12-30T00:00:00Z")).toEqual([]);
  });
});
