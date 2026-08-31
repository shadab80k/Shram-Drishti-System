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
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${getToken()}`,
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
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
