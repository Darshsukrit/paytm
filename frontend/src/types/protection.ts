export type DataMode = "actual" | "mock";
export interface ShieldAnalysis {
  analysis_id: string;
  input_type: string;
  input_text: string;
  risk_level: string;
  explanation: string;
  indicators: { indicator: string; source: string }[];
  details: Record<string, unknown>;
  rule_version: string;
  is_simulated: boolean;
  created_at: string;
}
export interface Grievance {
  case_id: string;
  complaint_text: string;
  customer_reference: string;
  category: string;
  verification_id: string | null;
  verification_state: string | null;
  state: string;
  version: number;
  is_simulated: boolean;
  proposal: string | null;
  resolution: string | null;
  available_actions: string[];
  policy: { explanation: string; result: string; tat_deadline: string | null };
  created_at: string;
}
export interface WorkflowEvent {
  id: string;
  action: string;
  actor: string | null;
  old_state: string | null;
  new_state: string | null;
  details: string | null;
  created_at: string;
}
