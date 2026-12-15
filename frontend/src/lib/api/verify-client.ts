import { BackendVerifyAdapter } from "@/lib/api/backend-verify-adapter";
import type { VerifyClient } from "@/types/verify";

let singletonClient: VerifyClient | null = null;

export function getVerifyClient(): VerifyClient {
  if (!singletonClient) {
    singletonClient = new BackendVerifyAdapter();
  }
  return singletonClient;
}
