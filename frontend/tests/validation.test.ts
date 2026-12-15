import { describe, expect, it } from "vitest";
import {
  createCaseSchema,
  loginSchema,
  MAX_EVIDENCE_FILE_SIZE_BYTES,
  validateEvidenceUploadFile,
} from "@/lib/validation/verify";

describe("Form & upload validation", () => {
  it("validates login credentials", () => {
    expect(loginSchema.safeParse({ username: "", password: "123" }).success).toBe(false);
    expect(loginSchema.safeParse({ username: "alice", password: "" }).success).toBe(false);
    expect(loginSchema.safeParse({ username: "alice", password: "secret" }).success).toBe(true);
  });

  it("validates create case inputs and idempotency key pattern", () => {
    const valid = createCaseSchema.safeParse({
      order_id: "VERIFIED_ORD_100",
      payment_reference: "UTR123456",
      amount_inr: "1499.00",
      currency: "INR",
      idempotency_key: "idem_1234567890abcdef",
    });
    expect(valid.success).toBe(true);

    const badKey = createCaseSchema.safeParse({
      order_id: "VERIFIED_ORD_100",
      amount_inr: "100",
      currency: "INR",
      idempotency_key: "short",
    });
    expect(badKey.success).toBe(false);

    const negativeAmount = createCaseSchema.safeParse({
      order_id: "VERIFIED_ORD_100",
      amount_inr: "-10",
      currency: "INR",
    });
    expect(negativeAmount.success).toBe(false);
  });

  it("validates evidence file size and MIME type", () => {
    const emptyFile = new File([], "empty.png", { type: "image/png" });
    expect(validateEvidenceUploadFile(emptyFile).valid).toBe(false);

    const hugeFile = new File(["x"], "huge.png", { type: "image/png" });
    Object.defineProperty(hugeFile, "size", { value: MAX_EVIDENCE_FILE_SIZE_BYTES + 1 });
    expect(validateEvidenceUploadFile(hugeFile).valid).toBe(false);

    const exeFile = new File(["MZ"], "malware.exe", { type: "application/x-msdownload" });
    expect(validateEvidenceUploadFile(exeFile).valid).toBe(false);

    const validPng = new File(["pngbytes"], "receipt.png", { type: "image/png" });
    expect(validateEvidenceUploadFile(validPng).valid).toBe(true);
  });
});
