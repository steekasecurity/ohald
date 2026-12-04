import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useToast } from "@/hooks/use-toast";
import { LogIn, ShieldCheck, ArrowLeft } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { authService } from "@/services/authService";

const Login = () => {
  const [step, setStep] = useState<'email' | 'password' | 'mfa'>('email');
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const { toast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { login, loginWithMFA, completeOIDCCallback } = useAuth();

  const { data: authConfig } = useQuery({
    queryKey: ['auth-config'],
    queryFn: async () => {
      try {
        const res = await authService.getAuthConfig();
        return res.data;
      } catch {
        return {
          passwordLoginEnabled: true,
          oidcEnabled: false,
          oidcProviderName: "Single Sign-On",
          mfaAvailable: true,
        };
      }
    },
  });

  const passwordLoginEnabled = authConfig?.passwordLoginEnabled !== false;
  const oidcEnabled = Boolean(authConfig?.oidcEnabled);
  const oidcProviderName = authConfig?.oidcProviderName || "Single Sign-On";

  useEffect(() => {
    const code = searchParams.get("code");
    const state = searchParams.get("state");
    if (!code || !state) return;

    const redirectUri = `${window.location.origin}/login`;
    setIsLoading(true);
    completeOIDCCallback({ code, state, redirectUri })
      .then(() => {
        toast({ title: "SSO Login successful", description: `Signed in via ${oidcProviderName}.` });
        navigate("/", { replace: true });
      })
      .catch((error) => {
        toast({
          title: "SSO Login failed",
          description: error instanceof Error ? error.message : "Unable to verify OIDC session",
          variant: "destructive",
        });
      })
      .finally(() => setIsLoading(false));
  }, [searchParams, completeOIDCCallback, navigate, oidcProviderName, toast]);

  const handleOIDCLogin = async () => {
    setIsLoading(true);
    try {
      const redirectUri = `${window.location.origin}/login`;
      const res = await authService.getOIDCAuthorizeUrl(redirectUri);
      if (res.data?.authorization_url) {
        window.location.href = res.data.authorization_url;
        return;
      }
      throw new Error("No OIDC authorization URL returned.");
    } catch (error) {
      toast({
        title: "SSO unavailable",
        description: error instanceof Error ? error.message : "Could not initiate SSO",
        variant: "destructive",
      });
      setIsLoading(false);
    }
  };

  const handleEmailSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (email) {
      setStep('password');
    }
  };

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const result = await login({ email, password });
      if (result.data?.requiresMFA) {
        setStep('mfa');
        toast({
          title: "MFA Required",
          description: "Enter the 6-digit code from your authenticator app.",
        });
      } else {
        toast({ title: "Login successful", description: "Welcome back!" });
        navigate("/");
      }
    } catch (error) {
      toast({
        title: "Login failed",
        description: error instanceof Error ? error.message : "Invalid credentials",
        variant: "destructive",
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleMFASubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      await loginWithMFA({ email, password, totpCode });
      toast({ title: "Login successful", description: "MFA verified." });
      navigate("/");
    } catch (error) {
      toast({
        title: "Verification failed",
        description: error instanceof Error ? error.message : "Invalid MFA code",
        variant: "destructive",
      });
    } finally {
      setIsLoading(false);
    }
  };

  const goBack = () => {
    if (step === 'password') {
      setStep('email');
      setPassword("");
    } else if (step === 'mfa') {
      setStep('password');
      setTotpCode("");
    }
  };

  return (
    <div className="min-h-screen bg-enterprise-navy flex items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="text-center">
          <CardTitle className="text-2xl font-bold">Sign In to Ohlad</CardTitle>
          <CardDescription>
            {step === 'email' && (passwordLoginEnabled ? "Sign in with SSO or your analyst credentials" : `Enterprise ${oidcProviderName} required`)}
            {step === 'password' && "Enter your password"}
            {step === 'mfa' && "Enter your 6-digit TOTP authenticator code"}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {step === 'email' && oidcEnabled && (
            <Button
              type="button"
              variant={passwordLoginEnabled ? "outline" : "default"}
              className="w-full"
              onClick={handleOIDCLogin}
              disabled={isLoading}
            >
              <ShieldCheck className="w-4 h-4 mr-2" />
              Continue with {oidcProviderName}
            </Button>
          )}

          {step === 'email' && oidcEnabled && passwordLoginEnabled && (
            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <span className="w-full border-t" />
              </div>
              <div className="relative flex justify-center text-xs uppercase">
                <span className="bg-background px-2 text-muted-foreground">Or Email</span>
              </div>
            </div>
          )}

          {step === 'email' && passwordLoginEnabled && (
            <form onSubmit={handleEmailSubmit} className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="email">Email</Label>
                <Input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  disabled={isLoading}
                  autoFocus
                />
              </div>
              <Button type="submit" className="w-full" disabled={isLoading || !email}>
                Continue
              </Button>
            </form>
          )}

          {step === 'password' && (
            <form onSubmit={handlePasswordSubmit} className="space-y-4">
              <div className="flex items-center space-x-2 text-sm text-gray-600 mb-4">
                <Button type="button" variant="ghost" size="sm" onClick={goBack} disabled={isLoading}>
                  <ArrowLeft className="w-4 h-4 mr-1" />
                  Back
                </Button>
                <span>{email}</span>
              </div>
              <div className="space-y-2">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  disabled={isLoading}
                  autoFocus
                />
              </div>
              <Button type="submit" className="w-full" disabled={isLoading}>
                <LogIn className="w-4 h-4 mr-2" />
                {isLoading ? "Signing in..." : "Sign In"}
              </Button>
            </form>
          )}

          {step === 'mfa' && (
            <form onSubmit={handleMFASubmit} className="space-y-4">
              <div className="flex items-center space-x-2 text-sm text-gray-600 mb-4">
                <Button type="button" variant="ghost" size="sm" onClick={goBack} disabled={isLoading}>
                  <ArrowLeft className="w-4 h-4 mr-1" />
                  Back
                </Button>
                <span>{email}</span>
              </div>
              <div className="space-y-2">
                <Label htmlFor="totp">TOTP Code</Label>
                <Input
                  id="totp"
                  type="text"
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="Enter 6-digit code"
                  maxLength={6}
                  required
                  disabled={isLoading}
                  autoFocus
                />
              </div>
              <Button type="submit" className="w-full" disabled={isLoading}>
                <LogIn className="w-4 h-4 mr-2" />
                {isLoading ? "Verifying..." : "Verify & Sign In"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default Login;
