export type VerificationState =
  | "VERIFIED"
  | "PENDING"
  | "MISMATCH"
  | "NOT_FOUND"
  | "POSSIBLE_DUPLICATE"
  | "UNVERIFIABLE"
  | "PROVIDER_UNAVAILABLE";

export type TransitionReasonCode =
  | "PROVIDER_CONFIRMED_SUCCESS"
  | "RECONCILIATION_MATCH"
  | "AMOUNT_MISMATCH"
  | "MERCHANT_MISMATCH"
  | "STATUS_MISMATCH"
  | "REFUND_DETECTED"
  | "PROVIDER_NO_RECORD"
  | "LOOKUP_EXHAUSTED"
  | "DUPLICATE_PROVIDER_REFERENCE"
  | "DUPLICATE_VERIFICATION_SESSION"
  | "DUPLICATE_IDEMPOTENCY_KEY"
  | "INSUFFICIENT_EVIDENCE"
  | "INCONSISTENT_EVIDENCE"
  | "PROVIDER_RESPONSE_MALFORMED"
  | "CHECKSUM_VALIDATION_FAILED"
  | "UNKNOWN_PROVIDER_STATUS"
  | "PROVIDER_TIMEOUT"
  | "PROVIDER_UNREACHABLE"
  | "PROVIDER_CIRCUIT_OPEN"
  | "CREDENTIALS_NOT_CONFIGURED"
  | "AWAITING_PROVIDER_RESPONSE"
  | "PROVIDER_REPORTED_PENDING"
  | "RETRY_AFTER_UNAVAILABLE";

export interface ExtractionClaim {
  utr_reference?: string | null;
  transaction_reference?: string | null;
  amount?: string | null;
  amount_in_paise?: number | null;
  displayed_timestamp?: string | null;
  beneficiary_name?: string | null;
  beneficiary_account?: string | null;
  model_name?: string | null;
  provider_id?: string | null;
  evidence_id?: string | null;
  extraction_confidence?: number | null;
}

export interface Evidence {
  evidence_id: string;
  verification_id: string;
  filename?: string;
  storage_id?: string;
  content_type?: string;
  size_bytes?: number;
  sha256?: string;
  previous_chain_hash?: string;
  request_hash?: string;
  response_hash?: string;
  chain_hash?: string;
  chain_valid?: boolean;
  created_at: string;
  is_simulated?: boolean;
}

export interface AuditEvent {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string;
  old_state?: string | null;
  new_state?: string | null;
  actor?: string | null;
  details?: string | null;
  created_at: string;
}

export interface VerificationCase {
  verification_id: string;
  merchant_id: string;
  order_id: string;
  payment_reference?: string | null;
  amount_paise: number;
  currency: "INR";
  state: VerificationState;
  reason_code?: TransitionReasonCode | string | null;
  provider_order_id?: string | null;
  provider_source: "LOCAL_TEST_ADAPTER" | "PAYTM_STAGING" | "BACKEND_API";
  is_simulated: boolean;
  error_code?: string | null;
  error_message?: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  evidence?: Evidence[];
  extracted_claim?: ExtractionClaim | null;
  audit_events?: AuditEvent[];
}

export interface CreateCaseInput {
  order_id: string;
  payment_reference?: string;
  amount_paise: number;
  currency?: "INR";
  idempotency_key?: string;
  callback_url?: string;
}

export interface VerificationResult {
  case_data: VerificationCase;
  extraction_status: "NOT_REQUESTED" | "EXTRACTED" | "MALFORMED" | "FAILED" | "SIMULATED" | "INCOMPLETE" | "LOW_QUALITY" | "CORRUPT_EVIDENCE" | "UNSUPPORTED_FILE" | "TIMEOUT" | "RATE_LIMITED" | "PROVIDER_ERROR" | "NOT_CONFIGURED" | "INTERNAL_ERROR";
  provider_lookup_status: "COMPLETED" | "PENDING" | "UNAVAILABLE" | "SIMULATED";
  reconciliation_status: "MATCHED" | "CONFLICT" | "PENDING" | "UNRESOLVED" | "SIMULATED";
}

export interface VerifyClient {
  readonly mode: "mock" | "backend";
  createCase(input: CreateCaseInput): Promise<VerificationCase>;
  uploadEvidence(caseId: string, file: File): Promise<Evidence>;
  analyzeCase(caseId: string, evidenceId: string, key?: string): Promise<VerificationResult>;
  getCase(caseId: string): Promise<VerificationCase>;
  listCases(): Promise<VerificationCase[]>;
}
