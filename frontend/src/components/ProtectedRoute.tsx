import { Navigate } from "react-router-dom";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { LogoutButton } from "./LogoutButton";

interface ProtectedRouteProps {
  children: React.ReactNode;
}

export const ProtectedRoute = ({ children }: ProtectedRouteProps) => {
  const { isAuthenticated, isLoading, user } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="flex items-center space-x-3 text-slate-700">
          <RefreshCw className="w-6 h-6 animate-spin text-enterprise-teal" />
          <span className="text-sm font-medium">Loading Ohlad session...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (String(user?.role || "").toUpperCase() === "EMPLOYEE") {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-white border border-slate-200 rounded-xl p-6 shadow-sm space-y-4 text-center">
          <div className="w-12 h-12 rounded-full bg-amber-100 text-amber-800 flex items-center justify-center mx-auto">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <h1 className="text-xl font-bold text-slate-900">Employee Account</h1>
          <p className="text-sm text-slate-600">
            Ohlad requires zero review time from standard employees. Access requests and owner verifications happen directly in Slack. Contact an administrator if you need Security Analyst or Admin console permissions.
          </p>
          <div className="pt-2 flex justify-center">
            <LogoutButton variant="outline" />
          </div>
        </div>
      </div>
    );
  }

  return <>{children}</>;
};
