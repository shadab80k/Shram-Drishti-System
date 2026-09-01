import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { UploadPanel } from "@/components/UploadPanel";

function res(status: number, body: unknown) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  return { ok: status >= 200 && status < 300, status, text: async () => text };
}

const establishments = {
  items: [
    { id: "est-1", code: "EST-2026-001", name: "Sunrise Textiles", district: "Surat" },
    { id: "est-2", code: "EST-2026-002", name: "Deccan Mills", district: "Coimbatore" },
  ],
};

const PNG_BYTES = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 1]);
const pngFile = () => new File([PNG_BYTES], "wage.png", { type: "image/png" });
/** PNG extension + MIME but plain-text bytes — must be caught by magic bytes. */
const lyingFile = () => new File(["hello plain text"], "wage.png", { type: "image/png" });

function uploadResponse(over = {}) {
  return {
    id: "doc-99",
    establishment_id: "est-1",
    doc_type: "wage_register",
    title: "wage.png",
    period: "2025-Q1-M1",
    sha256: "a".repeat(64),
    size_bytes: 12,
    storage_key: "documents/doc-99/wage.png",
    status: "processed",
    processing_run: { id: "run-1", version: "v2", status: "completed" },
    ...over,
  };
}

/** Stub global fetch BEFORE render so no real network call ever happens. */
function stubFetch(...queue: Array<ReturnType<typeof res> | Promise<ReturnType<typeof res>>>) {
  const mock = vi.fn();
  for (const item of queue) {
    mock.mockResolvedValueOnce(item);
  }
  vi.stubGlobal("fetch", mock);
  return mock;
}

/** Render as admin with the establishments call mocked; wait for it. */
async function renderPanel(
  onUploaded = vi.fn(),
  queue: Parameters<typeof stubFetch> = [res(200, establishments)]
) {
  const fetchMock = stubFetch(...queue);
  const user = userEvent.setup();
  const utils = render(<UploadPanel onUploaded={onUploaded} />);
  await screen.findByText(/Sunrise Textiles/i);
  return { ...utils, user, onUploaded, fetchMock };
}

async function pickAndSubmit(user: ReturnType<typeof userEvent.setup>, file: File) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement;
  await user.upload(input, file);
  await user.click(screen.getByRole("button", { name: /Upload & Process/i }));
}

const fileInput = () => document.querySelector('input[type="file"]') as HTMLInputElement;

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("UploadPanel — role-based visibility", () => {
  it("renders for the admin role (documents.upload)", async () => {
    localStorage.setItem("sd_role", "admin");
    const { container } = await renderPanel();
    expect(container.textContent).toContain("Upload Documents");
  });

  it("hides the upload action for the inspector role", () => {
    localStorage.setItem("sd_role", "inspector");
    const { container } = render(<UploadPanel onUploaded={vi.fn()} />);
    expect(container.textContent).not.toContain("Upload Documents");
    expect(container.children.length).toBe(0); // renders null
  });
});

describe("UploadPanel — render & validation", () => {
  it("renders the full form: selectors, period input, dropzone", async () => {
    localStorage.setItem("sd_role", "admin");
    await renderPanel();
    expect(screen.getByLabelText(/Establishment/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Document type/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Period/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /choose a file|drop a register page/i })
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Process/i })).toBeDisabled();
  });

  it("rejects a lying file (PNG name/MIME, text bytes) via magic bytes", async () => {
    localStorage.setItem("sd_role", "admin");
    const { user } = await renderPanel();

    await user.upload(fileInput(), lyingFile());

    expect(await screen.findByText(/Only PNG, JPEG and PDF are accepted/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Process/i })).toBeDisabled();
  });

  it("rejects a file over 25 MB client-side", async () => {
    localStorage.setItem("sd_role", "admin");
    const { user } = await renderPanel();
    const huge = new File([new Uint8Array(26 * 1024 * 1024)], "huge.png", { type: "image/png" });

    await user.upload(fileInput(), huge);

    expect(await screen.findByText(/File is too large/i)).toBeInTheDocument();
  });

  it("rejects an empty file", async () => {
    localStorage.setItem("sd_role", "admin");
    const { user } = await renderPanel();

    await user.upload(fileInput(), new File([new Uint8Array(0)], "empty.png", { type: "image/png" }));

    expect(await screen.findByText(/file is empty/i)).toBeInTheDocument();
  });

  it("accepts a valid PNG and enables the submit button", async () => {
    localStorage.setItem("sd_role", "admin");
    const { user } = await renderPanel();

    await user.upload(fileInput(), pngFile());

    expect(screen.getByText("wage.png")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Process/i })).toBeEnabled();
  });
});

describe("UploadPanel — submission flows", () => {
  it("uploads via the multipart endpoint and shows the success state", async () => {
    localStorage.setItem("sd_role", "admin");
    const onUploaded = vi.fn();
    const { fetchMock } = await renderPanel(onUploaded, [
      res(200, establishments),
      res(201, uploadResponse()),
    ]);

    await pickAndSubmit(userEvent.setup(), pngFile());
    // renderPanel consumed queue[0] for the establishments call; the second
    // queued response answers the upload itself
    await waitFor(() => {
      expect(screen.getByText(/Upload successful/i)).toBeInTheDocument();
    });
    expect(screen.getByText("doc-99")).toBeInTheDocument();
    expect(screen.getByText(/a{20}/)).toBeInTheDocument(); // sha shown
    expect(screen.getByText(/completed/i)).toBeInTheDocument();

    const call = fetchMock.mock.calls.find((c) => String(c[0]).includes("/documents/upload"));
    expect(call).toBeDefined();
    const body = (call?.[1] as RequestInit).body;
    expect(body).toBeInstanceOf(FormData);
    expect((body as FormData).get("establishment_id")).toBe("est-1");
    expect((body as FormData).get("doc_type")).toBe("wage_register");
    // multipart must NOT force a JSON Content-Type (browser sets the boundary)
    const headers = (call?.[1] as RequestInit).headers as Record<string, string>;
    expect(headers["Content-Type"]).toBeUndefined();

    expect(onUploaded).toHaveBeenCalledTimes(1); // parent refreshes list
  });

  it("handles the duplicate response (200 duplicate:true) explicitly", async () => {
    localStorage.setItem("sd_role", "admin");
    await renderPanel(vi.fn(), [
      res(200, establishments),
      res(200, uploadResponse({ duplicate: true, note: "already on record" })),
    ]);

    await pickAndSubmit(userEvent.setup(), pngFile());

    expect(await screen.findByText(/Duplicate upload — identical file/i)).toBeInTheDocument();
    expect(screen.getByText(/already on record/i)).toBeInTheDocument();
  });

  it.each([
    [413, { error: { code: "upload_too_large", message: "exceeds limit" } }, /maximum size is 25 MB/i],
    [415, { error: { code: "unsupported_media_type", message: "not allowed" } }, /Only PNG, JPEG and PDF are accepted/i],
    [422, { error: { code: "validation_error", message: "Unknown document type 'x'." } }, /unknown document type/i],
    [403, { error: { code: "forbidden", message: "role cannot upload" } }, /does not have permission to upload/i],
  ])("maps the backend %i error envelope to a friendly message", async (status, body, matcher) => {
    localStorage.setItem("sd_role", "admin");
    await renderPanel(vi.fn(), [res(200, establishments), res(status, body)]);

    await pickAndSubmit(userEvent.setup(), pngFile());

    expect(await screen.findByText(matcher)).toBeInTheDocument();
    // submit re-enabled after failure so the user can retry
    expect(screen.getByRole("button", { name: /Upload & Process/i })).toBeEnabled();
  });

  it("shows the loading state while the request is in flight", async () => {
    localStorage.setItem("sd_role", "admin");
    let resolveUpload: (v: unknown) => void = () => {};
    const pending = new Promise((r) => {
      resolveUpload = r;
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(res(200, establishments))
      .mockImplementationOnce(() => pending.then(() => res(201, uploadResponse())));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<UploadPanel onUploaded={vi.fn()} />);
    await screen.findByText(/Sunrise Textiles/i);

    await pickAndSubmit(user, pngFile());

    const btn = screen.getByRole("button", { name: /Uploading…/i });
    expect(btn).toBeDisabled();
    expect(fetchMock).toHaveBeenCalledTimes(2); // establishments + upload in flight

    resolveUpload(res(201, uploadResponse()));
    await screen.findByText(/Upload successful/i);
    // after success the picked file is cleared, so the button returns to its
    // idle label and is disabled until a new file is chosen
    const idle = screen.getByRole("button", { name: /Upload & Process/i });
    expect(idle).toBeDisabled();
  });

  it("surfaces a network failure as a friendly message", async () => {
    localStorage.setItem("sd_role", "admin");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(res(200, establishments))
      .mockRejectedValueOnce(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<UploadPanel onUploaded={vi.fn()} />);
    await screen.findByText(/Sunrise Textiles/i);

    await pickAndSubmit(user, pngFile());

    expect(await screen.findByText(/Upload failed/i)).toBeInTheDocument();
  });
});
