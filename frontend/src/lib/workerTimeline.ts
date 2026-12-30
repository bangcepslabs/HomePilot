import type { WorkerHealthHistoryEntry } from "./api";

export type WorkerTimelineBucket = {
  from: Date;
  to: Date;
  status: string | null;
  sampleAt: Date | null;
};

/** One visible cell per fixed time window; empty windows remain visibly empty. */
export function workerTimelineBuckets(
  samples: WorkerHealthHistoryEntry[],
  from: string,
  to: string,
  bucketCount = 48,
): WorkerTimelineBucket[] {
  const start = Date.parse(from);
  const end = Date.parse(to);
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return [];
  const count = Math.max(1, Math.min(168, Math.trunc(bucketCount) || 48));
  const width = (end - start) / count;
  const buckets = Array.from({ length: count }, (_, index) => ({
    from: new Date(start + index * width),
    to: new Date(start + (index + 1) * width),
    status: null as string | null,
    sampleAt: null as Date | null,
  }));

  for (const sample of samples) {
    const timestamp = Date.parse(sample.sampled_at_utc);
    if (!Number.isFinite(timestamp) || timestamp < start || timestamp > end) continue;
    const index = Math.min(count - 1, Math.floor((timestamp - start) / width));
    const bucket = buckets[index];
    if (bucket && (bucket.sampleAt === null || timestamp > bucket.sampleAt.getTime())) {
      bucket.status = sample.status;
      bucket.sampleAt = new Date(timestamp);
    }
  }
  return buckets;
}
