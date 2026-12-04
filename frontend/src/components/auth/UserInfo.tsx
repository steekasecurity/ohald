import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { User } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/hooks/use-toast";
import { authService } from "@/services/authService";

export const UserInfo = () => {
  const { user } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [isEditing, setIsEditing] = useState(false);
  const [formData, setFormData] = useState({
    name: "",
    email: "",
    role: "",
    department: "",
    title: "",
    slack_id: "",
    current_password: "",
    new_password: "",
  });

  useEffect(() => {
    setFormData({
      name: user?.name || "",
      email: user?.email || "",
      role: user?.role || "",
      department: (user as any)?.department || "",
      title: (user as any)?.title || "",
      slack_id: (user as any)?.slack_id || "",
      current_password: "",
      new_password: "",
    });
  }, [user]);

  const updateMut = useMutation({
    mutationFn: () =>
      authService.updateProfile({
        name: formData.name.trim(),
        department: formData.department.trim(),
        title: formData.title.trim(),
        slack_id: formData.slack_id.trim() || null,
        ...(formData.new_password
          ? {
              current_password: formData.current_password,
              new_password: formData.new_password,
            }
          : {}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["current-user"] });
      setIsEditing(false);
      setFormData((prev) => ({ ...prev, current_password: "", new_password: "" }));
      toast({
        title: "Profile Updated",
        description: "Your account details have been saved.",
      });
    },
    onError: (err: Error) => {
      toast({
        title: "Profile Update Failed",
        description: err.message,
        variant: "destructive",
      });
    },
  });

  const handleCancel = () => {
    setFormData({
      name: user?.name || "",
      email: user?.email || "",
      role: user?.role || "",
      department: (user as any)?.department || "",
      title: (user as any)?.title || "",
      slack_id: (user as any)?.slack_id || "",
      current_password: "",
      new_password: "",
    });
    setIsEditing(false);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm font-medium text-slate-700">
        <User className="w-4 h-4 text-enterprise-teal" />
        <span>Signed in as {formData.email}</span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="profile-name">Full Name</Label>
          <Input
            id="profile-name"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            disabled={!isEditing}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="profile-email">Email Address</Label>
          <Input id="profile-email" type="email" value={formData.email} disabled />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="profile-department">Department</Label>
          <Input
            id="profile-department"
            value={formData.department}
            onChange={(e) => setFormData({ ...formData, department: e.target.value })}
            disabled={!isEditing}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="profile-title">Job Title</Label>
          <Input
            id="profile-title"
            value={formData.title}
            onChange={(e) => setFormData({ ...formData, title: e.target.value })}
            disabled={!isEditing}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="profile-slack">Slack Member ID</Label>
          <Input
            id="profile-slack"
            placeholder="U01234567"
            value={formData.slack_id}
            onChange={(e) => setFormData({ ...formData, slack_id: e.target.value })}
            disabled={!isEditing}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="profile-role">Console Role</Label>
          <Input id="profile-role" value={formData.role} disabled />
        </div>
      </div>

      {isEditing && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-3 border-t border-slate-100">
          <div className="space-y-1.5">
            <Label htmlFor="profile-current-pass">Current Password (Only to change password)</Label>
            <Input
              id="profile-current-pass"
              type="password"
              value={formData.current_password}
              onChange={(e) => setFormData({ ...formData, current_password: e.target.value })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="profile-new-pass">New Password (Min 8 chars)</Label>
            <Input
              id="profile-new-pass"
              type="password"
              value={formData.new_password}
              onChange={(e) => setFormData({ ...formData, new_password: e.target.value })}
            />
          </div>
        </div>
      )}

      <div className="flex gap-2 pt-2">
        {isEditing ? (
          <>
            <Button
              onClick={() => updateMut.mutate()}
              disabled={!formData.name.trim() || updateMut.isPending}
              className="bg-enterprise-teal hover:bg-enterprise-teal/90"
            >
              {updateMut.isPending ? "Saving..." : "Save Changes"}
            </Button>
            <Button variant="outline" onClick={handleCancel}>
              Cancel
            </Button>
          </>
        ) : (
          <Button variant="outline" onClick={() => setIsEditing(true)}>
            Edit Profile
          </Button>
        )}
      </div>
    </div>
  );
};
