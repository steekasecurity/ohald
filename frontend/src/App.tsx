import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { FeatureFlagProvider } from "@/contexts/FeatureFlagContext";
import { PermissionProvider } from "@/contexts/PermissionContext";
import { useAuth } from "@/hooks/useAuth";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import Index from "./pages/Index";
import SystemConnectors from "./pages/SystemConnectors";
import ReviewDetails from "./pages/ReviewDetails";
import AuditLog from "./pages/AuditLog";
import Settings from "./pages/Settings";
import UsersAdmin from "./pages/UsersAdmin";
import NotFound from "./pages/NotFound";
import Login from "./pages/Login";
import UserProfile from "./pages/UserProfile";

const queryClient = new QueryClient();

const AppContent = () => {
  const { featureFlags, userRole, permissions, isLoading } = useAuth();

  return (
    <FeatureFlagProvider flags={featureFlags || {}} isLoading={isLoading}>
      <PermissionProvider userRole={userRole} permissions={permissions}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<ProtectedRoute><Index /></ProtectedRoute>} />
          <Route path="/profile" element={<ProtectedRoute><UserProfile /></ProtectedRoute>} />
          <Route path="/connectors" element={<ProtectedRoute><SystemConnectors /></ProtectedRoute>} />
          <Route path="/dashboard" element={<ProtectedRoute><Navigate to="/campaigns" replace /></ProtectedRoute>} />
          <Route path="/campaigns" element={<ProtectedRoute><ReviewDetails /></ProtectedRoute>} />
          <Route path="/review-details" element={<ProtectedRoute><Navigate to="/campaigns" replace /></ProtectedRoute>} />
          <Route path="/audit" element={<ProtectedRoute><AuditLog /></ProtectedRoute>} />
          <Route path="/settings" element={<ProtectedRoute><Settings /></ProtectedRoute>} />
          <Route path="/users" element={<ProtectedRoute><UsersAdmin /></ProtectedRoute>} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </PermissionProvider>
    </FeatureFlagProvider>
  );
};

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <AppContent />
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
