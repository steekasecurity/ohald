import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Terminal } from "lucide-react";

import { FeatureGate } from "@/components/FeatureGate";
import { Layout } from "@/components/Layout";
import { PasskeyManager } from "@/components/auth/PasskeyManager";
import { TOTPSetup } from "@/components/auth/TOTPSetup";
import { UserInfo } from "@/components/auth/UserInfo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { authService } from "@/services/authService";

const UserProfile = () => {
  const { toast } = useToast();
  const [deviceCode, setDeviceCode] = useState("");

  const deviceVerifyMut = useMutation({
    mutationFn: () => authService.verifyDeviceCode(deviceCode.trim().toUpperCase()),
    onSuccess: () => {
      toast({
        title: "Terminal CLI Session Authorized",
        description: `Approved CLI device code ${deviceCode.trim().toUpperCase()}.`,
      });
      setDeviceCode("");
    },
    onError: (err: Error) => {
      toast({
        title: "Invalid or Expired Device Code",
        description: err.message,
        variant: "destructive",
      });
    },
  });

  return (
    <Layout>
      <div className="min-h-full bg-slate-50">
        <div className="max-w-5xl mx-auto px-6 py-8 space-y-6">
          <div>
            <h1 className="text-3xl font-bold text-slate-900 mb-1">Profile, MFA & CLI Authorization</h1>
            <p className="text-slate-600 text-sm">
              Manage your personal profile, RFC 6238 TOTP authenticator app, and `ohlad login` terminal device codes.
            </p>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Profile Information</CardTitle>
              <CardDescription>Update your display name, department, Slack ID, or password.</CardDescription>
            </CardHeader>
            <CardContent>
              <UserInfo />
            </CardContent>
          </Card>

          <FeatureGate flag="enableMFA">
            <Card>
              <CardHeader>
                <CardTitle>Multi-Factor Authentication (TOTP)</CardTitle>
                <CardDescription>
                  Scan the QR code in 1Password, Google Authenticator, or Authy to protect console access.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <TOTPSetup />
              </CardContent>
            </Card>
          </FeatureGate>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Terminal className="w-5 h-5 text-enterprise-teal" />
                <span>Authorize Terminal CLI (`ohlad login`)</span>
              </CardTitle>
              <CardDescription>
                Run `ohlad login` in your terminal and enter the 8-character device code displayed on screen.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (deviceCode.trim()) deviceVerifyMut.mutate();
                }}
                className="flex flex-col sm:flex-row gap-3 items-end"
              >
                <div className="flex-1 w-full">
                  <Label htmlFor="cli-device-code">8-Character CLI Device Code</Label>
                  <Input
                    id="cli-device-code"
                    placeholder="ABCD-1234"
                    value={deviceCode}
                    onChange={(e) => setDeviceCode(e.target.value)}
                    className="font-mono uppercase"
                  />
                </div>
                <Button
                  type="submit"
                  disabled={!deviceCode.trim() || deviceVerifyMut.isPending}
                  className="bg-enterprise-teal hover:bg-enterprise-teal/90"
                >
                  {deviceVerifyMut.isPending ? "Authorizing..." : "Authorize CLI Device"}
                </Button>
              </form>
            </CardContent>
          </Card>

          <FeatureGate flag="enablePasskeys">
            <Card>
              <CardHeader>
                <CardTitle>Passkey Management</CardTitle>
                <CardDescription>WebAuthn hardware security keys</CardDescription>
              </CardHeader>
              <CardContent>
                <PasskeyManager />
              </CardContent>
            </Card>
          </FeatureGate>
        </div>
      </div>
    </Layout>
  );
};

export default UserProfile;
