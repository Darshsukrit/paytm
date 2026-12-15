import { LoginForm } from "@/features/auth/components/login-form";

export default function LoginPage() {
  return (
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-gradient-to-b from-[#EAF2FB] to-[#F8FAFC] p-10 lg:col-span-7 lg:flex">
        <div
          aria-hidden="true"
          className="pointer-events-none select-none font-sans text-[108px] font-semibold tracking-tighter text-[#0E2A47]/[0.06] leading-none"
        >
          RAKSHAK
        </div>

        <div className="max-w-md rounded-2xl bg-[#0E2A47] p-7 text-slate-100">
          <p className="font-mono text-xs text-teal-300">
            Argon2id · HttpOnly JWT · Merchant-scoped
          </p>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Merchant payment verification console
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-300">
            Authoritative server-side payment verification and cryptographic
            evidence tracking. Screenshots are supporting evidence only and
            never confirm settlement.
          </p>
        </div>
      </div>

      <div className="flex items-center justify-center bg-white px-6 py-12 lg:col-span-5">
        <div className="w-full max-w-sm space-y-6">
          <div className="space-y-1.5">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#0E2A47] font-mono text-xs font-semibold text-white">
                PR
              </div>
              <span className="text-sm font-semibold text-slate-900">
                Paytm Rakshak
              </span>
            </div>
            <h1 className="pt-2 text-2xl font-semibold tracking-tight text-slate-900">
              Sign in
            </h1>
            <p className="text-sm text-slate-600">
              Access your merchant verification workspace.
            </p>
          </div>

          <LoginForm />

          <p className="text-xs text-slate-500">
            Public self-registration is disabled. Contact your merchant
            administrator for account provisioning.
          </p>
        </div>
      </div>
    </div>
  );
}
