import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { cn } from "@/lib/utils";
import {
  FileText,
  Home,
  Menu,
  Network,
  Settings,
  Shield,
  User,
  Users,
  X,
} from "lucide-react";
import { LogoutButton } from "./LogoutButton";
import { FeatureGate } from "./FeatureGate";
import { PermissionGate } from "./PermissionGate";
import { FeatureFlagKey } from "@/types/featureFlags";
import { Permission } from "@/types/roles";
import { useAuth } from "@/hooks/useAuth";

const navigation = [
  { name: "Overview", href: "/", icon: Home },
  {
    name: "System Connectors",
    href: "/connectors",
    icon: Network,
    flag: "enableSystemConnectors" as FeatureFlagKey,
    permission: "organization.view" as Permission,
  },
  {
    name: "Access Reviews",
    href: "/campaigns",
    aliases: ["/review-details", "/dashboard"],
    icon: Shield,
    permission: "reviews.view" as Permission,
  },
  {
    name: "Audit Log",
    href: "/audit",
    icon: FileText,
    flag: "enableAuditLog" as FeatureFlagKey,
    permission: "audit.view" as Permission,
  },
  {
    name: "Policies & Alerts",
    href: "/settings",
    icon: Settings,
    permission: "settings.view" as Permission,
  },
  {
    name: "Team & Users",
    href: "/users",
    icon: Users,
    permission: "users.manage" as Permission,
  },
];

const formatRoleLabel = (role?: string | null) => {
  const upper = String(role || "").toUpperCase();
  if (upper === "GLOBAL_ADMIN") return "Global Admin";
  if (upper === "COMPANY_ADMIN") return "Company Admin";
  if (upper === "ANALYST") return "Security Analyst";
  return role || "Governance User";
};

export const Sidebar = () => {
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, userRole } = useAuth();

  const renderNavItem = (item: (typeof navigation)[0]) => {
    const isActive =
      location.pathname === item.href ||
      Boolean(item.aliases?.includes(location.pathname));
    const navItem = (
      <Link
        key={item.name}
        to={item.href}
        onClick={() => setMobileOpen(false)}
        className={cn(
          "flex items-center space-x-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors",
          isActive
            ? "bg-enterprise-teal text-white shadow-sm"
            : "text-gray-300 hover:bg-[#1e2530] hover:text-white"
        )}
      >
        <item.icon className="w-5 h-5 shrink-0" />
        <span>{item.name}</span>
      </Link>
    );

    let wrappedItem = item.permission ? (
      <PermissionGate key={item.name} permission={item.permission}>
        {navItem}
      </PermissionGate>
    ) : (
      navItem
    );

    if (item.flag) {
      wrappedItem = (
        <FeatureGate key={item.name} flag={item.flag}>
          {wrappedItem}
        </FeatureGate>
      );
    }

    return wrappedItem;
  };

  const sidebarBody = (
    <div className="w-64 bg-enterprise-dark border-r border-[#2e333a] border-t-4 border-t-[#fa6862] flex flex-col h-full">
      <div className="p-5 border-b border-[#2e333a]">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-enterprise-teal flex items-center justify-center shadow-sm">
              <Shield className="w-4 h-4 text-white" />
            </div>
            <div>
              <h1 className="text-white font-bold text-lg tracking-wide">Ohlad</h1>
              <p className="text-gray-400 text-[11px] uppercase tracking-wider">Access Governance</p>
            </div>
          </div>
          <button
            type="button"
            className="md:hidden text-gray-400 hover:text-white"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      <nav className="flex-1 p-4 space-y-1.5 overflow-y-auto">{navigation.map(renderNavItem)}</nav>

      <div className="p-4 border-t border-[#2e333a] space-y-2.5">
        {user && (
          <div className="px-3 py-2 rounded-lg bg-[#1c2128] border border-[#2e333a]">
            <div className="text-xs font-semibold text-white truncate">{user.name || user.email}</div>
            <div className="flex items-center justify-between gap-2 mt-1">
              <span className="text-[11px] text-gray-400 truncate">{user.email}</span>
            </div>
            <span className="inline-block mt-1.5 text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-enterprise-teal/20 text-[#ff9b96]">
              {formatRoleLabel(user.role || userRole)}
            </span>
          </div>
        )}
        <Link
          to="/profile"
          onClick={() => setMobileOpen(false)}
          className={cn(
            "flex items-center space-x-3 px-3 py-2 rounded-lg text-sm transition-colors w-full",
            location.pathname === "/profile"
              ? "bg-enterprise-teal text-white"
              : "text-gray-300 hover:bg-[#1e2530] hover:text-white"
          )}
        >
          <User className="w-5 h-5" />
          <span>Profile & MFA</span>
        </Link>
        <LogoutButton
          variant="ghost"
          className="w-full justify-start text-gray-300 hover:text-white hover:bg-[#1e2530]"
        />
      </div>
    </div>
  );

  return (
    <>
      <div className="md:hidden fixed top-0 inset-x-0 z-40 h-14 px-4 bg-enterprise-dark border-b border-[#2e333a] flex items-center justify-between">
        <div className="flex items-center space-x-2.5">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="p-1.5 rounded-md text-white hover:bg-[#1e2530]"
          >
            <Menu className="w-5 h-5" />
          </button>
          <span className="text-white font-bold text-base">Ohlad</span>
        </div>
        {user && (
          <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-[#1c2128] text-gray-300">
            {formatRoleLabel(user.role || userRole)}
          </span>
        )}
      </div>
      <div className="hidden md:flex h-full shrink-0">{sidebarBody}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 h-full">{sidebarBody}</div>
        </div>
      )}
    </>
  );
};
