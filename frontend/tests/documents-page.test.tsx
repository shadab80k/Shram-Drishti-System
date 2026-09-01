import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import DocumentsPage from "@/app/documents/page";

function res(status: number, body: unknown) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return { ok: status >= 200 && status < 300, status, text: async () => text };
}

const establishments = {
  items: [{ id: "est-1", code: "EST-2026-001", name: "Sunrise Textiles", district: "Surat" }],
};

const PNG_BYTES = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 1]);
const pngFile = () => new File([PNG_BYTES], "wage.png", { type: "image/png" });

const docListItem = {
  id: "doc-99",
  doc_type: "wage_register",
  title: "wage.png",
  period: "2025-Q1-M1",
  status: "processed",
  sha256: "b".repeat(64),
  size_bytes: 12,
  establishment_id: "est-1",
};

const uploadResult = {
  ...docListItem,
  storage_key: "documents/doc-99/wage.png",
  processing_run: { id: "run-1", version: "v2", status: "completed" },
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Documents page", () => {
  it("inspector role: list renders, upload action hidden, RBAC note shown", async () => {
    localStorage.setItem("sd_role", "inspector");
    vi.stubGlobal(
      "fetch",
      vi.fn((url: unknown) => {
        const u = String(url);
        if (u.includes("/establishments")) return Promise.resolve(res(200, establishments));
        return Promise.resolve(res(200, { items: [docListItem] }));
      })
    );

    render(<DocumentsPage />);

    expect(await screen.findByText("wage.png")).toBeInTheDocument();
    expect(screen.queryByText("Upload Documents")).not.toBeInTheDocument();
    expect(
      screen.getByText(/restricted to the admin role/i)
    ).toBeInTheDocument();
    expect(screen.getByText("EST-2026-001")).toBeInTheDocument(); // code via mapping
  });

  it("admin role: upload succeeds and the documents list refreshes with the new document", async () => {
    localStorage.setItem("sd_role", "admin");
    let uploaded = false;
    const fetchMock = vi.fn((url: unknown) => {
      const u = String(url);
      if (u.includes("/documents/upload")) {
        uploaded = true;
        return Promise.resolve(res(201, uploadResult));
      }
      if (u.includes("/documents")) {
        return Promise.resolve(res(200, uploaded ? { items: [docListItem] } : { items: [] }));
      }
      if (u.includes("/establishments")) return Promise.resolve(res(200, establishments));
      return Promise.resolve(res(404, { error: { code: "not_found", message: "no" } }));
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    render(<DocumentsPage />);

    // admin sees the upload panel; list starts empty
    expect(await screen.findByText("Upload Documents")).toBeInTheDocument();
    expect(await screen.findByText(/No documents match/i)).toBeInTheDocument();

    // pick a file and submit through the panel
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(input, pngFile());
    await user.click(screen.getByRole("button", { name: /Upload & Process/i }));

    // success banner + refreshed list now contains the uploaded document
    await screen.findByText(/Upload successful/i);
    await waitFor(() => {
      // empty state gone; the uploaded document renders as a table row link
      expect(screen.queryByText(/No documents match/i)).not.toBeInTheDocument();
      expect(screen.getByRole("link", { name: /wage\.png/i })).toBeInTheDocument();
    });

    const documentsCalls = fetchMock.mock.calls.filter(
      (c) => String(c[0]).includes("/documents?") || String(c[0]).includes("/documents&")
    );
    expect(documentsCalls.length).toBeGreaterThanOrEqual(2); // initial + refresh
  });

  it("list API failure shows the error banner", async () => {
    localStorage.setItem("sd_role", "inspector");
    vi.stubGlobal(
      "fetch",
      vi.fn((url: unknown) => {
        const u = String(url);
        if (u.includes("/establishments")) return Promise.resolve(res(200, establishments));
        return Promise.resolve(
          res(500, { error: { code: "internal", message: "documents service down" } })
        );
      })
    );

    render(<DocumentsPage />);

    expect(await screen.findByText(/documents service down/i)).toBeInTheDocument();
  });
});
