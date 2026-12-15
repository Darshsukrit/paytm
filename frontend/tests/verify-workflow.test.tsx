import { fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { VerifyWorkflow } from "@/features/verify/components/verify-workflow";
import { ApiError } from "@/types/error";

const client = vi.hoisted(() => ({ createCase: vi.fn(), uploadEvidence: vi.fn(), analyzeCase: vi.fn() }));
vi.mock("@/lib/api/verify-client", () => ({ getVerifyClient: () => client }));

const data = {
  verification_id: "case_1", merchant_id: "merchant_1", order_id: "order_1",
  amount_paise: 1000, state: "PENDING", currency: "INR", provider_source: "BACKEND_API",
  is_simulated: false, created_at: "2026-12-15T00:00:00Z", updated_at: "2026-12-15T00:00:00Z", version: 0,
};
beforeEach(() => {
  vi.clearAllMocks();
  client.createCase.mockResolvedValue(data);
  client.uploadEvidence.mockResolvedValue({ evidence_id: "ev_1" });
  client.analyzeCase.mockResolvedValue({
    case_data: data, extraction_status: "EXTRACTED",
    provider_lookup_status: "PENDING", reconciliation_status: "PENDING",
  });
});
afterEach(cleanup);

it("requires an attachment and runs create, upload, then analysis", async () => {
  const user = userEvent.setup();
  render(<VerifyWorkflow />);
  fireEvent.change(screen.getByLabelText("Order ID"), { target: { value: "order_1" } });
  fireEvent.change(screen.getByLabelText("Amount (INR)"), { target: { value: "10.00" } });
  await user.click(screen.getByRole("button", { name: "Continue to evidence" }));
  expect(await screen.findByRole("button", { name: "Upload & verify" })).toBeDisabled();
  fireEvent.change(await screen.findByLabelText("Upload supporting screenshot"), {
    target: { files: [new File(["%PDF"], "receipt.pdf", { type: "application/pdf" })] },
  });
  await user.click(screen.getByRole("button", { name: "Upload & verify" }));
  await screen.findByRole("button", { name: "Inspect full case" });
  expect(client.createCase).toHaveBeenCalledWith(expect.objectContaining({ amount_paise: 1000 }));
  expect(client.uploadEvidence).toHaveBeenCalledWith("case_1", expect.any(File));
  expect(client.analyzeCase).toHaveBeenCalledWith("case_1", "ev_1", expect.any(String));
  expect(client.createCase.mock.invocationCallOrder[0]!).toBeLessThan(client.uploadEvidence.mock.invocationCallOrder[0]!);
  expect(client.uploadEvidence.mock.invocationCallOrder[0]!).toBeLessThan(client.analyzeCase.mock.invocationCallOrder[0]!);
}, 15000);

it("retries analysis without duplicating the case, upload, or idempotency key", async () => {
  client.analyzeCase.mockRejectedValueOnce(new ApiError({
    type: "about:blank", status: 503, title: "Unavailable", detail: "Please retry",
  }));
  const user = userEvent.setup();
  render(<VerifyWorkflow />);
  fireEvent.change(screen.getByLabelText("Order ID"), { target: { value: "order_1" } });
  fireEvent.change(screen.getByLabelText("Amount (INR)"), { target: { value: "10" } });
  await user.click(screen.getByRole("button", { name: "Continue to evidence" }));
  fireEvent.change(await screen.findByLabelText("Upload supporting screenshot"), {
    target: { files: [new File(["%PDF"], "receipt.pdf", { type: "application/pdf" })] },
  });
  await user.click(screen.getByRole("button", { name: "Upload & verify" }));
  await screen.findByText("Please retry");
  await user.click(screen.getByRole("button", { name: /Retry/i }));
  await waitFor(() => expect(client.analyzeCase).toHaveBeenCalledTimes(2));
  expect(client.createCase).toHaveBeenCalledTimes(1);
  expect(client.uploadEvidence).toHaveBeenCalledTimes(1);
  expect(client.analyzeCase.mock.calls[0]![2]).toBe(client.analyzeCase.mock.calls[1]![2]);
}, 15000);
