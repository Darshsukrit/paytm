import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { VERIFICATION_STATE_META } from "@/features/verify/state-meta";
import type { VerificationState } from "@/types/verify";

export function VerificationStateBadge({
  state,
}: {
  state: VerificationState;
}) {
  const meta = VERIFICATION_STATE_META[state];
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}
