/**
 * Regression: the Establishments page must request a limit the backend's
 * GET /establishments/priority accepts (Query(20, le=100)). The page
 * previously sent limit=500, which FastAPI rejected with 422.
 */

import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

import EstablishmentsPage from "@/app/establishments/page";

function res(status: number, body: unknown) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return { ok: status >= 200 && status < 300, status, text: async () => text };
}

const items = [
  {
    id: "est-1",
    code: "EST-2026-001",
    name: "Sunrise Textiles",
    district: "Surat",
    score: 86,
    priority: "HIGH",
    finding_count: 31,
    why: "Cross-document inconsistency",
  },
];

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Establishments page — /priority limit contract", () => {
  it("requests the backend-supported limit (≤100), never 500", async () => {
    const fetchMock = vi.fn().mockResolvedValue(res(200, { items }));
    vi.stubGlobal("fetch", fetchMock);

    render(<EstablishmentsPage />);

    await screen.findByText("Sunrise Textiles");
    const [url] = fetchMock.mock.calls[0] as [string];
    const limit = Number(new URL(url).searchParams.get("limit"));
    expect(Number.isNaN(limit)).toBe(false);
    expect(limit).toBeLessThanOrEqual(100);
    expect(limit).not.toBe(500);
  });

  it("renders rows successfully — no 422 error banner", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(res(200, { items })));

    render(<EstablishmentsPage />);

    await screen.findByText("EST-2026-001");
    expect(screen.getByText("Sunrise Textiles")).toBeInTheDocument();
    expect(screen.queryByText(/greater than or equal|422|validation/i)).not.toBeInTheDocument();
  });

  it("still shows the error banner when the API genuinely fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        res(500, { error: { code: "internal", message: "priority service down" } })
      )
    );

    render(<EstablishmentsPage />);

    await waitFor(() => {
      expect(screen.getByText(/priority service down/i)).toBeInTheDocument();
    });
  });
});
