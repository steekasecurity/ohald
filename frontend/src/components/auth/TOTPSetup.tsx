import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { AlertTriangle, Copy, Shield, ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/hooks/use-toast";
import { authService } from "@/services/authService";

export const TOTPSetup = () => {
  const [verificationCode, setVerificationCode] = useState("");
  const [isSettingUp, setIsSettingUp] = useState(false);
  const { toast } = useToast();
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const { data: setupData, refetch: initiateSetup } = useQuery({
    queryKey: ["totp-setup"],
    queryFn: () => authService.setupTOTP().then((res) => res.data),
    enabled: false,
  });

  const verifyMutation = useMutation({
    mutationFn: (code: string) => authService.verifyTOTP(code),
    onSuccess: () => {
      toast({
        title: "TOTP Enabled",
        description: "Two-factor authentication is now active on your account.",
      });
      setIsSettingUp(false);
      setVerificationCode("");
      queryClient.invalidateQueries({ queryKey: ["current-user"] });
    },
    onError: () => {
      toast({
        title: "Verification failed",
        description: "Invalid 6-digit verification code. Please try again.",
        variant: "destructive",
      });
    },
  });

  const disableMutation = useMutation({
    mutationFn: (code: string) => authService.disableTOTP(code),
    onSuccess: () => {
      toast({
        title: "TOTP Disabled",
        description: "Two-factor authentication has been disabled.",
      });
      setVerificationCode("");
      queryClient.invalidateQueries({ queryKey: ["current-user"] });
    },
    onError: () => {
      toast({
        title: "Disable failed",
        description: "Invalid verification code. Please try again.",
        variant: "destructive",
      });
    },
  });

  const handleSetupTOTP = async () => {
    setIsSettingUp(true);
    await initiateSetup();
  };

  const handleCopySecret = () => {
    if (!setupData?.secret) return;
    navigator.clipboard?.writeText(setupData.secret);
    toast({ title: "Secret Copied", description: "Base32 TOTP key copied to clipboard." });
  };

  const totpEnabled = Boolean(user?.totp_enabled);

  if (!isSettingUp && !totpEnabled) {
    return (
      <div className="space-y-4">
        <div className="flex items-center space-x-2 text-amber-700 text-sm">
          <AlertTriangle className="w-5 h-5" />
          <span>Two-factor authentication is not enabled on this account.</span>
        </div>
        <Button
          onClick={handleSetupTOTP}
          className="bg-enterprise-teal hover:bg-enterprise-teal/90"
        >
          <Shield className="w-4 h-4 mr-2" />
          Enable Two-Factor Authentication (RFC 6238 TOTP)
        </Button>
      </div>
    );
  }

  if (totpEnabled) {
    return (
      <div className="space-y-4">
        <div className="flex items-center space-x-2 text-emerald-700 font-medium text-sm">
          <ShieldCheck className="w-5 h-5" />
          <span>Two-factor authentication is active.</span>
        </div>
        <Card className="border-slate-200">
          <CardHeader>
            <CardTitle className="text-base">Disable TOTP</CardTitle>
            <CardDescription>
              Enter a current 6-digit code from your authenticator app to disable TOTP.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="disable-code">Verification Code</Label>
              <Input
                id="disable-code"
                type="text"
                value={verificationCode}
                onChange={(e) => setVerificationCode(e.target.value)}
                placeholder="Enter 6-digit code"
                maxLength={6}
              />
            </div>
            <Button
              onClick={() => verificationCode.length === 6 && disableMutation.mutate(verificationCode)}
              variant="destructive"
              disabled={verificationCode.length !== 6 || disableMutation.isPending}
            >
              {disableMutation.isPending ? "Disabling..." : "Disable TOTP"}
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {setupData && (
        <Card className="border-slate-200">
          <CardHeader>
            <CardTitle className="text-base">Scan QR Code or Enter Secret Key</CardTitle>
            <CardDescription>
              Scan in 1Password, Google Authenticator, or Authy, then enter the 6-digit code below.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col md:flex-row items-center gap-6">
            <div className="p-3 bg-white border border-slate-200 rounded-lg shrink-0">
              <QRCodeSVG value={setupData.otpauthUri} size={160} />
            </div>
            <div className="flex-1 w-full space-y-3">
              <div>
                <div className="flex items-center justify-between mb-1">
                  <p className="text-xs font-medium text-slate-600">Base32 Secret Key:</p>
                  <Button type="button" variant="ghost" size="sm" onClick={handleCopySecret}>
                    <Copy className="w-3.5 h-3.5 mr-1" />
                    Copy Key
                  </Button>
                </div>
                <code className="block text-sm bg-slate-100 px-3 py-2 rounded font-mono break-all">
                  {setupData.secret}
                </code>
              </div>
              <div>
                <p className="text-xs font-medium text-slate-600 mb-1">Provisioning URI:</p>
                <code className="block text-xs bg-slate-50 px-3 py-2 rounded font-mono break-all text-slate-700">
                  {setupData.otpauthUri}
                </code>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      <Card className="border-slate-200">
        <CardHeader>
          <CardTitle className="text-base">Verify Setup</CardTitle>
          <CardDescription>
            Enter the 6-digit code from your authenticator app to activate MFA.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="verification-code">Verification Code</Label>
            <Input
              id="verification-code"
              type="text"
              value={verificationCode}
              onChange={(e) => setVerificationCode(e.target.value)}
              placeholder="Enter 6-digit code"
              maxLength={6}
            />
          </div>
          <div className="flex gap-2">
            <Button
              onClick={() => verificationCode.length === 6 && verifyMutation.mutate(verificationCode)}
              disabled={verificationCode.length !== 6 || verifyMutation.isPending}
              className="bg-enterprise-teal hover:bg-enterprise-teal/90"
            >
              {verifyMutation.isPending ? "Verifying..." : "Verify & Enable TOTP"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setIsSettingUp(false);
                setVerificationCode("");
              }}
            >
              Cancel Setup
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
};
