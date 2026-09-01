"use client";

/**
 * API client for the Shram-Drishti backend.
 *
 * Auth: demo token per role (RBAC demo). Token is stored in localStorage
 * under the selected role; production would use an SSO session instead.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export const DEMO_TOKENS: Record<string, { token: string; label: string }> = {
  inspector: { token: "inspector-token-1", label: "Inspector (R. Mehta)" },
  supervisor: { token: "supervisor-token-1", label: "Supervisor (A. Sharma)" },
  auditor: { token: "auditor-token-1", label: "Auditor (V. Iyer)" },
  kb_admin: { token: "kbadmin-token-1", label: "KB Admin (S. Rao)" },
  admin: { token: "admin-token-1", label: "System Admin" },
};

export function getRole(): string {
  if (typeof window === "undefined") return "inspector";
  return localStorage.getItem("sd_role") ?? "inspector";
}

export function getToken(): string {
  if (typeof window === "undefined") return DEMO_TOKENS.inspector.token;
  const role = getRole();
  return DEMO_TOKENS[role]?.token ?? DEMO_TOKENS.inspector.token;
}

export function setRole(role: string) {
  localStorage.setItem("sd_role", role);
  window.location.reload();
}

// Mirrors backend ROLE_PERMISSIONS (app/security/rbac.py) for UI visibility.
// UI hiding is UX only — the backend 403 remains authoritative.
export const ROLE_PERMISSIONS: Record<string, string[]> = {
  inspector: ["findings.read", "documents.read", "evidence.read", "kb.read", "risk.read"],
  supervisor: ["findings.read", "documents.read", "evidence.read", "kb.read", "risk.read"],
  auditor: ["findings.read", "documents.read", "evidence.read", "kb.read", "risk.read", "audit.read"],
  kb_admin: ["documents.read", "evidence.read", "kb.read", "kb.approve", "risk.read"],
  admin: ["documents.upload", "documents.read", "findings.read", "audit.read", "risk.read"],
};

export function canUpload(): boolean {
  return ROLE_PERMISSIONS[getRole()]?.includes("documents.upload") ?? false;
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers: Record<string, string> = {
    Authorization: `Bearer ${getToken()}`,
  };
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { ...headers, ...(options.headers as Record<string, string> | undefined)},
  });
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    /* non-JSON */
  }
  if (!res.ok) {
    const err = (body as { error?: { code?: string; message?: string } })?.error;
    throw new ApiError(
      err?.code ?? `http_${res.status}`,
      err?.message ?? `Request failed (${res.status})`,
      res.status
    );
  }
  return body as T;
}

// ---------- shared types ----------

/** Document types accepted by POST /documents/upload (matches backend allowlist). */
export const DOC_TYPES = [
  "wage_register",
  "attendance_register",
  "epf_statement",
  "licence",
  "unknown",
] as const;

export const MAX_UPLOAD_MB = 25;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;

/**
 * GET /establishments/priority accepts limit ≤ 100 (backend Query(20, le=100)).
 * The Establishments page fetches the supported max; larger values are
 * rejected with 422. Keep in sync with the backend contract.
 */
export const PRIORITY_LIMIT_MAX = 100;

export interface UploadResult {
  id: string;
  establishment_id: string;
  doc_type: string;
  title: string;
  period: string;
  sha256: string;
  size_bytes: number;
  storage_key: string;
  status: string;
  duplicate?: boolean;
  note?: string;
  processing_run?: {
    id: string;
    version: string;
    status: string;
    evidence_rows?: number;
    field_count?: number;
  };
}

/** Upload one document via the multipart endpoint (B-1). */
export async function uploadDocument(payload: {
  file: File;
  establishmentId: string;
  docType: string;
  period: string;
}): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", payload.file, payload.file.name);
  form.append("establishment_id", payload.establishmentId);
  form.append("doc_type", payload.docType);
  form.append("period", payload.period);
  return api<UploadResult>("/documents/upload", { method: "POST", body: form });
}

export interface EstablishmentItem {
  id: string;
  code: string;
  name: string;
  district: string;
}

export interface DocumentItem {
  id: string;
  doc_type: string;
  title: string;
  period: string;
  status: string;
  sha256: string;
  size_bytes: number;
  establishment_id: string;
}

export interface PriorityItem {
  id: string;
  code: string;
  name: string;
  district: string;
  score: number;
  priority: string;
  finding_count: number;
  why: string;
}

export interface RiskFactor {
  factor_key: string;
  label: string;
  points: number;
  weight: number;
  raw_value: number;
  finding_ids: string[];
}

export interface RiskPayload {
  score: number;
  priority: string;
  score_version: string;
  model_name: string;
  finding_count: number;
  explanation: string;
  recommended_next_step: string;
  factors: RiskFactor[];
}

export interface FindingListItem {
  id: string;
  finding_code: string;
  establishment_id: string;
  establishment_code: string;
  finding_type: string;
  title: string;
  severity: string;
  status: string;
  confidence: number;
  risk_contribution: number;
  period: string;
  entity: string;
  kb_verified: boolean;
  created_at: string;
}

export interface EvidenceItem {
  evidence_id: string;
  reason: string;
  document_id: string;
  document_title: string;
  doc_type: string;
  page_number: number;
  bbox: number[] | null;
  extracted_text: string;
  confidence: number;
  document_sha256: string;
}

export interface FindingDetail {
  id: string;
  finding_code: string;
  establishment: { id: string; code: string; name: string } | null;
  finding_type: string;
  title: string;
  description: string;
  severity: string;
  status: string;
  confidence: number;
  detail: Record<string, unknown>;
  recommended_verification: string;
  suggested_action: string;
  detector: string;
  rule_code: string;
  rule_version: string;
  risk_contribution: number;
  evidence: EvidenceItem[];
  requirement: {
    requirement_code: string | null;
    title?: string;
    description?: string;
    citation?: string;
    disclaimer?: string;
    evidence_expectation?: string;
    kb_verified?: boolean;
    note?: string;
  };
  human_review: {
    reviewer: string;
    decision: string;
    note: string;
    at: string;
  }[];
  system_interpretation: string;
  ai_boundary: string;
}
