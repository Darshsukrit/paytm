import { apiFetch } from "@/lib/api/http";
import type {
  AuditEvent, CreateCaseInput, Evidence, ExtractionClaim, VerificationCase,
  VerificationResult, VerificationState, VerifyClient,
} from "@/types/verify";

interface BackendEvidence {
  evidence_id: string; storage_id: string; case_id: string;
  sha256: string; content_type: string; byte_size: number; created_at: string;
}
interface BackendCase {
  case_id: string; merchant_id: string; order_id: string; amount_paise: number;
  state: VerificationState; created_at: string; updated_at: string; version: number;
  last_transition_reason?: string | null; is_simulated: boolean;
  evidence?: BackendEvidence[]; extracted_claim?: ExtractionClaim | null;
}
interface BackendAnalysis {
  case: BackendCase;
  metadata: { extraction_status: VerificationResult["extraction_status"] };
  candidate_claims: ExtractionClaim | null;
}

function mapEvidence(raw: BackendEvidence): Evidence {
  return {
    evidence_id: raw.evidence_id, verification_id: raw.case_id, storage_id: raw.storage_id,
    sha256: raw.sha256, content_type: raw.content_type, size_bytes: raw.byte_size,
    created_at: raw.created_at,
  };
}
function mapCase(raw: BackendCase): VerificationCase {
  return {
    verification_id: raw.case_id, merchant_id: raw.merchant_id, order_id: raw.order_id,
    amount_paise: raw.amount_paise, currency: "INR", state: raw.state,
    reason_code: raw.last_transition_reason ?? null,
    provider_source: raw.is_simulated ? "LOCAL_TEST_ADAPTER" : "BACKEND_API",
    is_simulated: raw.is_simulated, version: raw.version,
    created_at: raw.created_at, updated_at: raw.updated_at,
    evidence: raw.evidence?.map(mapEvidence) ?? [], extracted_claim: raw.extracted_claim,
  };
}

export class BackendVerifyAdapter implements VerifyClient {
  public readonly mode = "backend" as const;

  async createCase(input: CreateCaseInput): Promise<VerificationCase> {
    return mapCase(await apiFetch<BackendCase>("/api/verify", {
      method: "POST", headers: { "Idempotency-Key": input.idempotency_key || crypto.randomUUID() },
      body: JSON.stringify({ order_id: input.order_id, amount_paise: input.amount_paise }),
    }));
  }

  async uploadEvidence(caseId: string, file: File): Promise<Evidence> {
    const body = new FormData();
    body.set("file", file);
    return mapEvidence(await apiFetch<BackendEvidence>(
      `/api/verify/${encodeURIComponent(caseId)}/evidence`, { method: "POST", body },
    ));
  }

  async analyzeCase(caseId: string, evidenceId: string, key = crypto.randomUUID()): Promise<VerificationResult> {
    const raw = await apiFetch<BackendAnalysis>(`/api/verify/${encodeURIComponent(caseId)}/analyze`, {
      method: "POST", headers: { "Idempotency-Key": key },
      body: JSON.stringify({ evidence_id: evidenceId }),
    });
    const data = { ...mapCase(raw.case), extracted_claim: raw.candidate_claims };
    return {
      case_data: data, extraction_status: raw.metadata.extraction_status,
      provider_lookup_status: data.state === "PROVIDER_UNAVAILABLE" ? "UNAVAILABLE"
        : data.state === "PENDING" ? "PENDING" : "COMPLETED",
      reconciliation_status: data.state === "VERIFIED" ? "MATCHED"
        : data.state === "MISMATCH" ? "CONFLICT" : data.state === "PENDING" ? "PENDING" : "UNRESOLVED",
    };
  }

  async getCase(caseId: string): Promise<VerificationCase> {
    const path = `/api/verify/${encodeURIComponent(caseId)}`;
    const [raw, audit] = await Promise.all([
      apiFetch<BackendCase>(path),
      apiFetch<{ items: AuditEvent[] }>(`${path}/audit?limit=100`),
    ]);
    return { ...mapCase(raw), audit_events: audit.items };
  }

  async listCases(): Promise<VerificationCase[]> {
    const raw = await apiFetch<{ items: BackendCase[] }>("/api/verify?limit=100");
    return raw.items.map(mapCase);
  }
}
