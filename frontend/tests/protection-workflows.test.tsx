import { fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import ShieldPage from "@/app/(dashboard)/shield/page";
import ResolvePage from "@/app/(dashboard)/resolve/page";

const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/http", () => ({ apiFetch: request }));
afterEach(cleanup);
beforeEach(() => { request.mockReset(); });

it("runs a labeled mock Shield example and displays saved advisory results", async () => {
  request.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path.endsWith("/config")) return { mock_enabled: true };
    if (init?.method === "POST") return {
      analysis_id: "analysis_1", input_type: "sms", input_text: "Example", risk_level: "HIGH",
      explanation: "Threat indicators require review", indicators: [], details: {},
      rule_version: "v3", is_simulated: true, created_at: "2026-12-16T00:00:00Z",
    };
    return { items: [] };
  });
  const user = userEvent.setup();
  render(<ShieldPage />);
  await user.click(await screen.findByRole("button", { name: "Load mock example" }));
  expect(screen.getByRole("button", { name: "Analyze" })).toBeDisabled();
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: "Analyze" }));
  await screen.findByText("Threat indicators require review");
  const call = request.mock.calls.find(([, init]) => init?.method === "POST");
  expect(call).toBeDefined();
  expect(JSON.parse(call![1].body)).toMatchObject({ data_mode: "mock", consent: true, input_type: "sms" });
  expect(call![1].headers["Idempotency-Key"]).toBeTruthy();
  expect(screen.getByText("HIGH")).toBeInTheDocument();
}, 15000);

it("submits an actual grievance and records a reviewer action with the current version", async () => {
  const grievance = {
    case_id: "case_1", complaint_text: "Refund not received", category: "refund_not_received",
    state: "AWAITING_APPROVAL", version: 0, is_simulated: false, verification_id: null,
    policy: { explanation: "Review supporting evidence" }, proposal: null, resolution: null,
    available_actions: ["resolve"], created_at: "2026-12-16T00:00:00Z",
  };
  request.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path.endsWith("/config")) return { mock_enabled: true };
    if (init?.method === "POST" && path.endsWith("/actions"))
      return { ...grievance, state: "RESOLVED", version: 1, available_actions: [], resolution: "Confirmed with customer" };
    if (init?.method === "POST") return grievance;
    return { items: [] };
  });
  const user = userEvent.setup();
  render(<ResolvePage />);
  fireEvent.change(screen.getByLabelText("Complaint description"), { target: { value: "Refund not received" } });
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: "Submit grievance" }));
  await screen.findByText("case_1");
  const create = request.mock.calls.find(([, init]) => init?.method === "POST");
  expect(JSON.parse(create![1].body)).toMatchObject({ data_mode: "actual", transaction_reference: null });
  await user.selectOptions(screen.getByLabelText("Review action"), "resolve");
  fireEvent.change(screen.getByLabelText("Reason or resolution details"), { target: { value: "Confirmed with customer" } });
  await user.click(screen.getByRole("button", { name: "Save review action" }));
  await screen.findByText("RESOLVED");
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/resolve/cases/case_1/actions",
    expect.objectContaining({ body: JSON.stringify({ action: "resolve", reason: "Confirmed with customer", expected_version: 0 }) })));
}, 15000);
