import { z } from "zod";

export const MAX_EVIDENCE_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MiB (matches backend evidence_validator.py)
export const ALLOWED_EVIDENCE_MIME_TYPES = [
  "image/jpeg",
  "image/png",
  "application/pdf",
  "image/gif",
] as const;

export const loginSchema = z.object({
  username: z.string().trim().min(1, "Username is required").max(255),
  password: z.string().min(1, "Password is required"),
});

export type LoginFormValues = z.infer<typeof loginSchema>;

export const createCaseSchema = z.object({
  order_id: z
    .string()
    .trim()
    .min(1, "Order ID is required")
    .max(255, "Order ID must be at most 255 characters")
    .regex(/^[a-zA-Z0-9@_.-]+$/, "Use letters, numbers, @, _, . or - for the order ID"),
  payment_reference: z
    .string()
    .trim()
    .max(128, "Payment reference / UTR must be at most 128 characters")
    .optional()
    .or(z.literal("")),
  amount_inr: z
    .string()
    .trim()
    .min(1, "Amount is required")
    .refine((value) => {
      try { inrToPaise(value); return true; } catch { return false; }
    }, "Enter a positive INR amount with at most two decimal places"),
  currency: z.literal("INR"),
  idempotency_key: z
    .string()
    .trim()
    .optional()
    .or(z.literal(""))
    .refine(
      (val) => !val || /^[a-zA-Z0-9_-]{16,64}$/.test(val),
      "Idempotency key must be 16-64 chars (alphanumeric, _ or -)"
    ),
});

export type CreateCaseFormValues = z.infer<typeof createCaseSchema>;

export interface FileValidationResult {
  valid: boolean;
  error?: string;
}

export function validateEvidenceUploadFile(file: File): FileValidationResult {
  if (file.size === 0) {
    return { valid: false, error: "File is empty." };
  }
  if (file.size > MAX_EVIDENCE_FILE_SIZE_BYTES) {
    return {
      valid: false,
      error: "File exceeds the 10 MiB maximum limit.",
    };
  }
  if (
    !ALLOWED_EVIDENCE_MIME_TYPES.includes(
      file.type as (typeof ALLOWED_EVIDENCE_MIME_TYPES)[number]
    )
  ) {
    return {
      valid: false,
      error: "Unsupported file type. Upload PNG, JPEG, GIF, or PDF.",
    };
  }
  return { valid: true };
}


export function inrToPaise(value: string): number {
  if (!/^[0-9]+(?:\.[0-9]{1,2})?$/.test(value.trim())) throw new Error("Invalid INR amount");
  const [rupees, fraction = ""] = value.trim().split(".");
  const paise = Number(rupees) * 100 + Number(fraction.padEnd(2, "0"));
  if (!Number.isSafeInteger(paise) || paise <= 0 || paise > 2_147_483_647) {
    throw new Error("Amount is outside the supported range");
  }
  return paise;
}
