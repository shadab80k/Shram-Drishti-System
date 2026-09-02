import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

import FindingsPage from "@/app/findings/page";
import OverviewPage from "@/app/page";

function res(status: number, body: unknown) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => text,
  };
}

// -- fixtures shaped exactly like the real API responses --

const metrics = {
  counts: {
    establishments: 12,
    documents: 96,
    findings: 214,
    open_findings: 71,
    risk_scores: 12,
  },
  findings_by_severity: { critical: 3, high: 22, medium: 96, low: 93 },
  findings_by_type: {
    cross_doc_mismatch: 30,
    missing_document: 24,
    missing_field: 40,
    numeric_inconsistency: 18,
    repeated_issue: 20,
    duplicate_record: 6,
    date_inconsistency: 10,
    pattern_anomaly: 12,
  },
};

const priorityItems = [
  {
    id: "est-1",
    code: "EST-2026-001",
    name: "Sunrise Textiles Pvt Ltd",
    district: "Surat",
    score: 86,
    priority: "HIGH",
    finding_count: 31,
    why: "Cross-document inconsistency\nMissing required record",
  },
  {
    id: "est-2",
    code: "EST-2026-002",
    name: "Deccan Spinning Mills",
    district: "Coimbatore",
    score: 12,
    priority: "LOW",
    finding_count: 1,
    why: "Low-confidence extraction",
  },
];

const finding = {
  id: "f-1",
  finding_code: "FD-CROSS-014",
  establishment_id: "est-1",
  establishment_code: "EST-2011-003",
  finding_type: "cross_doc_mismatch",
  title: "Wage register vs attendance register headcount mismatch",
  severity: "high",
  status: "new",
  confidence: 0.82,
  risk_contribution: 30,
};

// ---------------------------------------------------------------------------
// Overview page
// ---------------------------------------------------------------------------

describe("Overview page (smoke + error states)", () => {
  it("renders KPI cards and the priorities table once metrics load", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(res(200, metrics))
      .mockResolvedValueOnce(res(200, { items: priorityItems }));
    vi.stubGlobal("fetch", fetchMock);

    render(<OverviewPage />);

    // loading state shows first
    expect(screen.getByText(/loading system metrics/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Sunrise Textiles Pvt Ltd")).toBeInTheDocument();
    });
    expect(screen.getByText("EST-2026-001")).toBeInTheDocument();
    expect(screen.getByText("HIGH")).toBeInTheDocument();
    expect(screen.getByText("Establishments")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("renders the error banner when /metrics fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        res(503, { error: { code: "unavailable", message: "metrics unavailable" } })
      )
    );

    render(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText(/metrics unavailable/i)).toBeInTheDocument();
    });
    // KPI section must not render without data
    expect(screen.queryByText("Establishments")).not.toBeInTheDocument();
  });

  it("renders the error banner when /establishments/priority fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(res(200, metrics))
        .mockResolvedValueOnce(
          res(401, { error: { code: "unauthorized", message: "token expired" } })
        )
    );

    render(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText(/token expired/i)).toBeInTheDocument();
    });
  });

  it("renders with an empty priority list", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(res(200, metrics))
        .mockResolvedValueOnce(res(200, { items: [] }))
    );

    render(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText("Inspection Command Overview")).toBeInTheDocument();
    });
    // empty priority list: header renders, no priority rows appear
    expect(screen.queryByText("EST-2026-001")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Findings page
// ---------------------------------------------------------------------------

describe("Findings page (smoke + error states)", () => {
  it("renders the findings table once data loads", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(res(200, { items: [finding] }))
    );

    render(<FindingsPage />);

    // the finding title is the primary column link; code column was removed
    // in the v3 hierarchy pass (title-first scanning)
    await waitFor(() => {
      expect(screen.getByRole("link", { name: "Wage register vs attendance register headcount mismatch" })).toBeInTheDocument();
    });
    // severity/status render via chips (uppercased / humanized);
    // "new" also appears in the status filter dropdown, so target the chip
    expect(screen.getByText("HIGH")).toBeInTheDocument();
    expect(screen.getByText("new", { selector: "span.chip" })).toBeInTheDocument();
    expect(screen.getByText("EST-2011-003")).toBeInTheDocument();
  });

  it("renders the error banner when /findings fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        res(500, { error: { code: "internal", message: "findings service down" } })
      )
    );

    render(<FindingsPage />);

    await waitFor(() => {
      expect(screen.getByText(/findings service down/i)).toBeInTheDocument();
    });
  });
});
