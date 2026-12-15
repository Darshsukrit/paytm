import type { VerificationState } from "@/types/verify";

export interface StateDisplayMeta {
  label: string;
  tone: "emerald" | "amber" | "rose" | "slate" | "orange" | "indigo" | "neutral";
  summary: string;
  nextAction: string;
}

export const VERIFICATION_STATE_META: Record<VerificationState, StateDisplayMeta> = {
  VERIFIED: {
    label: "VERIFIED",
    tone: "emerald",
    summary:
      "Authoritative provider confirmation received. Merchant, reference, amount, and currency match.",
    nextAction: "Safe to fulfill order or mark settlement confirmed.",
  },
  PENDING: {
    label: "PENDING",
    tone: "amber",
    summary:
      "Provider reports the transaction is still pending or has not reached finality.",
    nextAction: "Wait for webhook update or re-check status before fulfilling.",
  },
  MISMATCH: {
    label: "MISMATCH",
    tone: "rose",
    summary:
      "Provider record exists, but one or more required fields (amount, merchant, or status) conflict.",
    nextAction: "Do not fulfill. Inspect discrepancy details and escalate if needed.",
  },
  NOT_FOUND: {
    label: "NOT_FOUND",
    tone: "slate",
    summary:
      "Authoritative provider lookup succeeded and returned no matching transaction record.",
    nextAction: "Verify order ID / payment reference with the customer.",
  },
  POSSIBLE_DUPLICATE: {
    label: "POSSIBLE_DUPLICATE",
    tone: "orange",
    summary:
      "This payment reference or event is already linked to an earlier verification case.",
    nextAction: "Review the earlier case before taking any fulfillment action.",
  },
  UNVERIFIABLE: {
    label: "UNVERIFIABLE",
    tone: "indigo",
    summary:
      "Required identifiers, valid checksum, or an authorized payment source were unavailable.",
    nextAction: "Provide valid order identifiers or review provider response errors.",
  },
  PROVIDER_UNAVAILABLE: {
    label: "PROVIDER_UNAVAILABLE",
    tone: "neutral",
    summary:
      "Provider timeout, network failure, circuit breaker open, or missing credentials. Never treated as NOT_FOUND.",
    nextAction: "Retry verification once provider connectivity recovers.",
  },
};
