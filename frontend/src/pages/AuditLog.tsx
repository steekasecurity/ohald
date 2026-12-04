
import { Layout } from "@/components/Layout";
import { LiveAlertsPanel } from "@/components/LiveAlertsPanel";
import { AuditLogTable } from "@/components/AuditLogTable";
import { ComplianceReports } from "@/components/ComplianceReports";

const AuditLog = () => {
  return (
    <Layout>
      <div className="h-full bg-white overflow-auto">
        <div className="max-w-7xl mx-auto px-6 py-8">
          <h1 className="text-3xl font-bold text-enterprise-text mb-2">
            Alerts, Reporting & Audit Log
          </h1>
          <p className="text-gray-600 mb-8">
            Real-time alerts, comprehensive audit trails, and compliance reporting for complete visibility
          </p>
          
          <div className="space-y-8">
            <LiveAlertsPanel />
            <AuditLogTable />
            <ComplianceReports />
          </div>
        </div>
      </div>
    </Layout>
  );
};

export default AuditLog;
