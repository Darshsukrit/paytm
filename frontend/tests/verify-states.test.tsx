import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VerificationResultPanel } from "@/features/verify/components/result-panel";
import type { VerificationCase, VerificationState } from "@/types/verify";

const ALL_STATES: VerificationState[] = [
  "VERIFIED",
  "PENDING",
  "MISMATCH",
  "NOT_FOUND",
  "POSSIBLE_DUPLICATE",
  "UNVERIFIABLE",
  "PROVIDER_UNAVAILABLE",
];

function makeCase(state: VerificationState, isSimulated: boolean): VerificationCase {
  return {
    verification_id: `ver_${state}`,
    merchant_id: "m_test",
    order_id: `${state}_ORD_1`,
    amount_paise: 149900,
    currency: "INR",
    state,
    reason_code: "TEST_REASON",
    provider_source: isSimulated ? "LOCAL_TEST_ADAPTER" : "BACKEND_API",
    is_simulated: isSimulated,
    version: 1,
    created_at: "2026-12-15T10:00:00Z",
    updated_at: "2026-12-15T10:00:01Z",
  };
}

describe("VerificationResultPanel", () => {
  it.each(ALL_STATES)("renders state %s and its reason code", (state) => {
    render(<VerificationResultPanel data={makeCase(state, true)} />);
    expect(screen.getByText(state)).toBeInTheDocument();
    expect(screen.getByText("TEST_REASON")).toBeInTheDocument();
    expect(screen.getByText("Simulated (Local Test Adapter)")).toBeInTheDocument();
  });

  it("shows authoritative confirmation banner ONLY for non-simulated VERIFIED", () => {
    const { rerender } = render(
      <VerificationResultPanel data={makeCase("VERIFIED", true)} />
    );
    expect(
      screen.queryByText(/Payment confirmed by authoritative backend provider lookup/i)
    ).not.toBeInTheDocument();

    rerender(<VerificationResultPanel data={makeCase("VERIFIED", false)} />);
    expect(
      screen.getByText(/Payment confirmed by authoritative backend provider lookup/i)
    ).toBeInTheDocument();
  });
});
