import "@testing-library/jest-dom/vitest";

// recharts ResponsiveContainer measures via ResizeObserver, which jsdom
// does not implement; a no-op stub keeps chart rendering from crashing.
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
const g = globalThis as unknown as { ResizeObserver?: unknown };
g.ResizeObserver ??= ResizeObserverStub;
