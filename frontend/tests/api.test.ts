import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, getToken } from "@/lib/api";

// api() only touches res.ok/res.status/res.text(), so a plain stub is enough
function resOf(status: number, text: string) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => text,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("api client", () => {
  it("returns parsed JSON on success", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(resOf(200, '{"counts":{"establishments":12}}'));
    vi.stubGlobal("fetch", fetchMock);

    const out = await api<{ counts: { establishments: number } }>("/metrics");
    expect(out.counts.establishments).toBe(12);
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/metrics"),
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: "Bearer inspector-token-1",
        }),
      })
    );
  });

  it("uses the demo token of the selected role", () => {
    localStorage.setItem("sd_role", "admin");
    expect(getToken()).toBe("admin-token-1");
  });

  it("throws ApiError with code+status from the backend error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          resOf(403, '{"error":{"code":"forbidden","message":"role cannot upload"}}')
        )
    );

    const err = await api("/documents/upload").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    const apiErr = err as ApiError;
    expect(apiErr.code).toBe("forbidden");
    expect(apiErr.status).toBe(403);
    expect(apiErr.message).toBe("role cannot upload");
  });

  it("falls back to http_<status> when the error body is not the envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(resOf(500, "Internal Error")));

    const err = (await api("/metrics").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("http_500");
    expect(err.message).toBe("Request failed (500)");
  });

  it("falls back on non-JSON error bodies (e.g. a proxy HTML page)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(resOf(502, "<html>Bad Gateway</html>"))
    );

    const err = (await api("/metrics").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("http_502");
    expect(err.message).toBe("Request failed (502)");
  });

  it("returns null for an empty successful body", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(resOf(204, "")));

    await expect(api("/health/ready")).resolves.toBeNull();
  });

  it("propagates network failures to the caller (pages render the error state)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("connection refused"))
    );

    await expect(api("/metrics")).rejects.toThrow("connection refused");
  });
});
