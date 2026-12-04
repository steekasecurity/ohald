import { Key } from "lucide-react";

export const PasskeyManager = () => {
  return (
    <div className="flex items-start gap-3 p-4 rounded-lg bg-slate-50 border border-slate-200 text-sm text-slate-600">
      <Key className="w-5 h-5 text-slate-400 shrink-0 mt-0.5" />
      <div>
        <div className="font-medium text-slate-800">WebAuthn Passkeys Delegated to SSO</div>
        <p className="text-xs text-slate-600 mt-1">
          Hardware security keys and biometric passkeys are enforced via your upstream OIDC Identity Provider (Google Workspace, Microsoft Entra ID, or Okta), alongside local RFC 6238 TOTP above.
        </p>
      </div>
    </div>
  );
};
