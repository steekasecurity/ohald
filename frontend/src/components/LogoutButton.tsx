
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { LogOut } from "lucide-react";
import { cn } from "@/lib/utils";

interface LogoutButtonProps {
  variant?: "default" | "ghost" | "outline";
  size?: "default" | "sm" | "lg";
  showIcon?: boolean;
  showText?: boolean;
  className?: string;
}

export const LogoutButton = ({ 
  variant = "ghost", 
  size = "default",
  showIcon = true,
  showText = true,
  className
}: LogoutButtonProps) => {
  const { logout, isLoggingOut } = useAuth();

  return (
    <Button
      variant={variant}
      size={size}
      onClick={() => logout()}
      disabled={isLoggingOut}
      className={cn(className)}
    >
      {showIcon && <LogOut className="w-4 h-4 mr-2" />}
      {showText && (isLoggingOut ? "Logging out..." : "Logout")}
    </Button>
  );
};
