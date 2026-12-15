import { apiFetch } from "@/lib/api/http";
import { ApiError } from "@/types/error";
import type {
  CreateCaseInput,
  Evidence,
  VerificationCase,
  VerificationResult,
  VerificationState,
  VerifyClient,
} from "@/types/verify";

interface BackendVerifyResponse {
  verification_id: string;
  merchant_id: string;
  order_id: string;
  amount_paise: number;
  state: VerificationState;
  created_at: string;
  updated_at: string;
  version: number;
  provider_order_id?: string | null;
  error_code?: string | null;
  error_message?: string | null;
}

interface BackendEvidenceResponse {
  verification_id: string;
  chain_valid: boolean;
  chain_length: number;
  records: Array<{
    evidence_id: string;
    verification_id: string;
    previous_chain_hash: string;
    request_hash: string;
    response_hash: string;
    chain_hash: string;
    created_at: string;
    chain_valid: boolean;
  }>;
}

function mapBackendCase(raw: BackendVerifyResponse): VerificationCase {
  return {
    verification_id: raw.verification_id,
    merchant_id: raw.merchant_id,
    order_id: raw.order_id,
    amount_paise: raw.amount_paise,
    currency: "INR",
    state: raw.state,
    reason_code: raw.error_code ?? null,
    provider_order_id: raw.provider_order_id ?? null,
    provider_source: "BACKEND_API",
    is_simulated: false,
    error_code: raw.error_code ?? null,
    error_message: raw.error_message ?? null,
    version: raw.version,
    created_at: raw.created_at,
    updated_at: raw.updated_at,
  };
}

export class BackendVerifyAdapter implements VerifyClient {
  public readonly mode = "backend" as const;

  async createCase(input: CreateCaseInput): Promise<VerificationCase> {
    const raw = await apiFetch<BackendVerifyResponse>("/api/verify", {
      method: "POST",
      headers: input.idempotency_key
        ? { "Idempotency-Key": input.idempotency_key }
        : undefined,
      body: JSON.stringify({
        order_id: input.order_id,
        amount_paise: input.amount_paise,
        callback_url: input.callback_url ?? null,
        idempotency_key: input.idempotency_key ?? null,
      }),
    });
    return mapBackendCase(raw);
  }

  async uploadEvidence(caseId: string, file: File): Promise<Evidence> {
    void caseId;
    void file;
    throw new ApiError({
      type: "about:blank",
      title: "Backend endpoint not implemented",
      status: 501,
      detail:
        "POST /api/v1/verify/cases/{id}/evidence is not yet implemented on the backend.",
    });
  }

  async analyzeCase(caseId: string): Promise<VerificationResult> {
    const caseData = await this.getCase(caseId);
    return {
      case_data: caseData,
      extraction_status: "NOT_REQUESTED",
      provider_lookup_status:
        caseData.state === "PROVIDER_UNAVAILABLE"
          ? "UNAVAILABLE"
          : caseData.state === "PENDING"
            ? "PENDING"
            : "COMPLETED",
      reconciliation_status:
        caseData.state === "VERIFIED"
          ? "MATCHED"
          : caseData.state === "MISMATCH"
            ? "CONFLICT"
            : caseData.state === "PENDING"
              ? "PENDING"
              : "UNRESOLVED",
    };
  }

  async getCase(caseId: string): Promise<VerificationCase> {
    const raw = await apiFetch<BackendVerifyResponse>(`/api/verify/${encodeURIComponent(caseId)}`, {
      method: "GET",
    });
    let evidence: Evidence[] = [];
    try {
      const evRes = await apiFetch<BackendEvidenceResponse>(
        `/api/verify/${encodeURIComponent(caseId)}/evidence`,
        { method: "GET" }
      );
      evidence = evRes.records.map((r) => ({
        evidence_id: r.evidence_id,
        verification_id: r.verification_id,
        previous_chain_hash: r.previous_chain_hash,
        request_hash: r.request_hash,
        response_hash: r.response_hash,
        chain_hash: r.chain_hash,
        chain_valid: r.chain_valid,
        created_at: r.created_at,
        is_simulated: false,
      }));
    } catch {
      evidence = [];
    }

    return {
      ...mapBackendCase(raw),
      evidence,
    };
  }

  async listCases(): Promise<VerificationCase[]> {
    throw new ApiError({
      type: "about:blank",
      title: "Backend endpoint not implemented",
      status: 501,
      detail:
        "GET /api/v1/verify/cases is not yet implemented on the backend.",
    });
  }
}
