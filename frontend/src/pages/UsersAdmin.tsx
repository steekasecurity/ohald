import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  KeyRound,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  UserMinus,
  Users,
} from "lucide-react";

import { Layout } from "@/components/Layout";
import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { usePermission } from "@/contexts/PermissionContext";
import { useAuth } from "@/hooks/useAuth";
import { useToast } from "@/hooks/use-toast";
import { ManagedUserRecord, userService } from "@/services/userService";

const UsersAdmin = () => {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const { user: currentUser } = useAuth();
  const canManageUsers = usePermission("users.manage");

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("ALL");
  const [isAddOpen, setIsAddOpen] = useState(false);

  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState("ANALYST");
  const [newDepartment, setNewDepartment] = useState("Security");
  const [newTitle, setNewTitle] = useState("Security Analyst");
  const [newSlackId, setNewSlackId] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const { data: usersResp, isLoading } = useQuery({
    queryKey: ["managed-users"],
    queryFn: () => userService.getUsers({ limit: 200 }),
    enabled: canManageUsers,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      userService.createUser({
        email: newEmail.trim(),
        name: newName.trim(),
        role: newRole,
        department: newDepartment.trim(),
        title: newTitle.trim(),
        ...(newSlackId.trim() ? { slack_id: newSlackId.trim() } : {}),
        ...(newPassword.trim() ? { password: newPassword.trim() } : {}),
        is_active: true,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["managed-users"] });
      setIsAddOpen(false);
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      setNewSlackId("");
      toast({
        title: "Team Member Added",
        description: "User account created and ready for console login.",
      });
    },
    onError: (err: Error) => {
      toast({ title: "Could Not Create User", description: err.message, variant: "destructive" });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: Record<string, any> }) =>
      userService.updateUser(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["managed-users"] });
      toast({ title: "User Updated", description: "Role or account status saved." });
    },
    onError: (err: Error) => {
      toast({ title: "Update Failed", description: err.message, variant: "destructive" });
    },
  });

  const resetMfaMutation = useMutation({
    mutationFn: (id: string) => userService.resetUserMfa(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["managed-users"] });
      toast({
        title: "MFA Reset Complete",
        description: "TOTP enrollment cleared. The user can re-enroll on next sign-in.",
      });
    },
    onError: (err: Error) => {
      toast({ title: "MFA Reset Failed", description: err.message, variant: "destructive" });
    },
  });

  if (!canManageUsers) {
    return (
      <Layout>
        <div className="max-w-3xl mx-auto px-6 py-16">
          <Card>
            <CardContent className="p-8 text-center space-y-3">
              <ShieldAlert className="w-10 h-10 text-amber-600 mx-auto" />
              <h1 className="text-xl font-bold text-slate-900">Administrator Access Required</h1>
              <p className="text-sm text-slate-600">
                Team role assignments, analyst invitations, and MFA resets require Company Admin or Global Admin privileges.
              </p>
            </CardContent>
          </Card>
        </div>
      </Layout>
    );
  }

  const users: ManagedUserRecord[] = usersResp?.data || [];
  const isGlobalAdmin = String(currentUser?.role || "").toUpperCase() === "GLOBAL_ADMIN";

  const filteredUsers = users.filter((u) => {
    if (roleFilter !== "ALL" && String(u.role || "").toUpperCase() !== roleFilter) {
      return false;
    }
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      String(u.name || "").toLowerCase().includes(q) ||
      String(u.email || "").toLowerCase().includes(q) ||
      String(u.department || "").toLowerCase().includes(q)
    );
  });

  const adminCount = users.filter((u) =>
    ["GLOBAL_ADMIN", "COMPANY_ADMIN"].includes(String(u.role || "").toUpperCase())
  ).length;
  const analystCount = users.filter(
    (u) => String(u.role || "").toUpperCase() === "ANALYST"
  ).length;
  const activeCount = users.filter((u) => u.is_active !== false).length;

  return (
    <Layout>
      <div className="min-h-full bg-slate-50">
        <div className="max-w-7xl mx-auto px-6 py-8 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-3xl font-bold text-slate-900 mb-1">
                Team & Console Access Management
              </h1>
              <p className="text-slate-600 text-sm">
                Invite Security Analysts and Administrators, manage RBAC roles, link Slack IDs for SoD approvals, and reset TOTP MFA.
              </p>
            </div>

            <Dialog open={isAddOpen} onOpenChange={setIsAddOpen}>
              <DialogTrigger asChild>
                <Button className="bg-enterprise-teal hover:bg-enterprise-teal/90">
                  <Plus className="w-4 h-4 mr-2" />
                  Add User / Analyst
                </Button>
              </DialogTrigger>
              <DialogContent className="max-w-lg">
                <DialogHeader>
                  <DialogTitle>Invite Console User or Directory Identity</DialogTitle>
                  <DialogDescription>
                    Grant Security Analyst or Company Admin access, or register an employee directory record.
                  </DialogDescription>
                </DialogHeader>
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label htmlFor="new-user-name">Full Name</Label>
                      <Input
                        id="new-user-name"
                        placeholder="Taylor Morgan"
                        value={newName}
                        onChange={(e) => setNewName(e.target.value)}
                      />
                    </div>
                    <div>
                      <Label htmlFor="new-user-email">Work Email</Label>
                      <Input
                        id="new-user-email"
                        type="email"
                        placeholder="taylor@company.com"
                        value={newEmail}
                        onChange={(e) => setNewEmail(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label htmlFor="new-user-role">Console Role</Label>
                      <select
                        id="new-user-role"
                        value={newRole}
                        onChange={(e) => setNewRole(e.target.value)}
                        className="w-full h-10 rounded-md border border-input bg-white px-3 text-sm"
                      >
                        <option value="ANALYST">Security Analyst (Reviews & Gate Execution)</option>
                        <option value="COMPANY_ADMIN">Company Admin (Connectors & Policies)</option>
                        {isGlobalAdmin && (
                          <option value="GLOBAL_ADMIN">Global Admin (Full Appliance Access)</option>
                        )}
                        <option value="EMPLOYEE">Employee (Directory Only, No Console)</option>
                      </select>
                    </div>
                    <div>
                      <Label htmlFor="new-user-dept">Department</Label>
                      <Input
                        id="new-user-dept"
                        placeholder="Security"
                        value={newDepartment}
                        onChange={(e) => setNewDepartment(e.target.value)}
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label htmlFor="new-user-title">Job Title</Label>
                      <Input
                        id="new-user-title"
                        placeholder="Security Analyst"
                        value={newTitle}
                        onChange={(e) => setNewTitle(e.target.value)}
                      />
                    </div>
                    <div>
                      <Label htmlFor="new-user-slack">Slack Member ID (Optional)</Label>
                      <Input
                        id="new-user-slack"
                        placeholder="U01234567"
                        value={newSlackId}
                        onChange={(e) => setNewSlackId(e.target.value)}
                      />
                    </div>
                  </div>
                  <div>
                    <Label htmlFor="new-user-password">Initial Password (Optional for SSO users)</Label>
                    <Input
                      id="new-user-password"
                      type="password"
                      placeholder="Set initial login password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                    />
                  </div>
                  <Button
                    onClick={() => createMutation.mutate()}
                    disabled={!newEmail.trim() || !newName.trim() || createMutation.isPending}
                    className="w-full bg-enterprise-teal hover:bg-enterprise-teal/90"
                  >
                    {createMutation.isPending ? "Creating User..." : "Create User Account"}
                  </Button>
                </div>
              </DialogContent>
            </Dialog>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card>
              <CardContent className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs font-medium text-slate-500 uppercase">Total Identities</div>
                  <div className="text-2xl font-bold text-slate-900 mt-1">{users.length}</div>
                  <div className="text-xs text-slate-500 mt-0.5">{activeCount} active accounts</div>
                </div>
                <Users className="w-8 h-8 text-enterprise-teal" />
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs font-medium text-slate-500 uppercase">Administrators</div>
                  <div className="text-2xl font-bold text-slate-900 mt-1">{adminCount}</div>
                  <div className="text-xs text-slate-500 mt-0.5">Connector & policy owners</div>
                </div>
                <ShieldCheck className="w-8 h-8 text-emerald-600" />
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs font-medium text-slate-500 uppercase">Security Analysts</div>
                  <div className="text-2xl font-bold text-slate-900 mt-1">{analystCount}</div>
                  <div className="text-xs text-slate-500 mt-0.5">Reviewers & Strong-Gate operators</div>
                </div>
                <KeyRound className="w-8 h-8 text-indigo-600" />
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="pb-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-lg">Organization Users & Role Assignments</CardTitle>
                  <CardDescription>
                    Separation of Duties: Company Admins configure systems and policies; Security Analysts execute Strong-Gate revocations.
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <Input
                      placeholder="Search name, email, department..."
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      className="pl-9 w-64 h-9 text-sm"
                    />
                  </div>
                  <select
                    aria-label="Filter by role"
                    value={roleFilter}
                    onChange={(e) => setRoleFilter(e.target.value)}
                    className="h-9 rounded-md border border-slate-200 bg-white px-3 text-sm"
                  >
                    <option value="ALL">All Roles</option>
                    <option value="GLOBAL_ADMIN">Global Admins</option>
                    <option value="COMPANY_ADMIN">Company Admins</option>
                    <option value="ANALYST">Security Analysts</option>
                    <option value="EMPLOYEE">Employees</option>
                  </select>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="py-12 flex justify-center">
                  <RefreshCw className="w-6 h-6 animate-spin text-enterprise-teal" />
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-700">
                        <th className="text-left py-2.5 px-3 font-semibold">Identity</th>
                        <th className="text-left py-2.5 px-3 font-semibold">Department / Title</th>
                        <th className="text-left py-2.5 px-3 font-semibold">Role</th>
                        <th className="text-left py-2.5 px-3 font-semibold">MFA</th>
                        <th className="text-left py-2.5 px-3 font-semibold">Status</th>
                        <th className="text-left py-2.5 px-3 font-semibold">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredUsers.map((u) => {
                        const isSelf = String(u.id) === String(currentUser?.id);
                        return (
                          <tr key={u.id} className="border-b border-slate-100 hover:bg-slate-50/70">
                            <td className="py-3 px-3">
                              <div className="font-medium text-slate-900">{u.name}</div>
                              <div className="text-xs text-slate-500">{u.email}</div>
                              {u.slack_id && (
                                <div className="text-[11px] font-mono text-slate-500">
                                  Slack: {u.slack_id}
                                </div>
                              )}
                            </td>
                            <td className="py-3 px-3">
                              <div className="text-slate-800">{u.department || "Unassigned"}</div>
                              <div className="text-xs text-slate-500">{u.title || ""}</div>
                            </td>
                            <td className="py-3 px-3">
                              <select
                                aria-label={`Role for ${u.email}`}
                                value={String(u.role || "EMPLOYEE").toUpperCase()}
                                disabled={isSelf || (!isGlobalAdmin && u.role === "GLOBAL_ADMIN")}
                                onChange={(e) =>
                                  updateMutation.mutate({
                                    id: u.id,
                                    data: { role: e.target.value },
                                  })
                                }
                                className="h-8 rounded border border-slate-200 bg-white px-2 text-xs font-medium"
                              >
                                <option value="ANALYST">ANALYST</option>
                                <option value="COMPANY_ADMIN">COMPANY_ADMIN</option>
                                {(isGlobalAdmin || u.role === "GLOBAL_ADMIN") && (
                                  <option value="GLOBAL_ADMIN">GLOBAL_ADMIN</option>
                                )}
                                <option value="EMPLOYEE">EMPLOYEE</option>
                              </select>
                            </td>
                            <td className="py-3 px-3">
                              {u.totp_enabled ? (
                                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800">
                                  TOTP Enabled
                                </span>
                              ) : (
                                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600">
                                  Not Enrolled
                                </span>
                              )}
                            </td>
                            <td className="py-3 px-3">
                              <StatusBadge status={u.is_active ? "ACTIVE" : "INACTIVE"} />
                            </td>
                            <td className="py-3 px-3">
                              <div className="flex flex-wrap gap-2">
                                {!isSelf && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() =>
                                      updateMutation.mutate({
                                        id: u.id,
                                        data: { is_active: !u.is_active },
                                      })
                                    }
                                    disabled={updateMutation.isPending}
                                  >
                                    {u.is_active ? (
                                      <>
                                        <UserMinus className="w-3.5 h-3.5 mr-1 text-red-600" />
                                        Deactivate
                                      </>
                                    ) : (
                                      <>
                                        <UserCheck className="w-3.5 h-3.5 mr-1 text-emerald-600" />
                                        Activate
                                      </>
                                    )}
                                  </Button>
                                )}
                                <Button
                                  size="sm"
                                  variant="outline"
                                  aria-label={`Reset MFA for ${u.email}`}
                                  onClick={() => resetMfaMutation.mutate(u.id)}
                                  disabled={resetMfaMutation.isPending}
                                >
                                  <KeyRound className="w-3.5 h-3.5 mr-1" />
                                  Reset MFA
                                </Button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </Layout>
  );
};

export default UsersAdmin;
