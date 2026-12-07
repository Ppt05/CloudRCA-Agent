// Times typed in the UI are Asia/Ho_Chi_Minh wall-clock (UTC+7, no DST); the API takes Unix microseconds.
const VN_OFFSET_MINUTES = 7 * 60;
export const MINUTE_US = 60_000_000;

export function toUtcMicros(local: string): number {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(local);
  if (!match) throw new Error('Thời gian không hợp lệ');
  const [, y, mo, d, h, mi, s] = match;
  const utcMs = Date.UTC(+y, +mo - 1, +d, +h, +mi, s ? +s : 0) - VN_OFFSET_MINUTES * 60_000;
  return utcMs * 1000;
}

export function liveWindows(startLocal: string, endLocal: string) {
  const start = toUtcMicros(startLocal), end = toUtcMicros(endLocal);
  if (end <= start) throw new Error('Thời điểm kết thúc phải sau thời điểm bắt đầu');
  if (end - start > 120 * MINUTE_US) throw new Error('Cửa sổ sự cố tối đa 2 giờ');
  return { window: [start, end], baseline: [start - 20 * MINUTE_US, start - 10 * MINUTE_US] };
}
