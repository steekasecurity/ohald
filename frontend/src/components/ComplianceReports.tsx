import { useQuery } from "@tanstack/react-query";
import { Calendar, Download, FileText } from "lucide-react";

import { StatusBadge } from "./StatusBadge";
import { useToast } from "@/hooks/use-toast";
import { auditService } from "@/services/auditService";
import { campaignService } from "@/services/campaignService";

export const ComplianceReports = () => {
  const { toast } = useToast();
  const { data: reportsResponse, isLoading } = useQuery({
    queryKey: ["compliance-reports"],
    queryFn: () => auditService.getComplianceReports(),
  });
  const reports: any[] = reportsResponse?.data || [];

  const handleDownloadPack = async (report: any) => {
    try {
      await campaignService.downloadEvidencePack(report.params?.campaignId ?? report.id);
      toast({
        title: "Signed Evidence ZIP Downloaded",
        description: `Exported ${report.name}.`,
      });
    } catch (err: any) {
      toast({
        title: "Download Failed",
        description: err?.message || "Could not export evidence pack.",
        variant: "destructive",
      });
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-lg">
      <div className="border-b border-slate-200 p-6">
        <h2 className="text-xl font-semibold text-slate-900 mb-1">
          SOC2 / ISO 27001 Certification Evidence Packs
        </h2>
        <p className="text-slate-600 text-sm">
          Cryptographically bound PDF certifications and CSV raw findings generated per review campaign.
        </p>
      </div>

      <div className="p-6">
        {!isLoading && reports.length === 0 ? (
          <div className="text-center py-8 text-slate-500 text-sm">
            No review campaigns found yet. Create a campaign in <strong>Access Reviews</strong> to
            generate signed SOC2 evidence packs.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {reports.map((report) => (
              <div
                key={report.id}
                className="border border-slate-200 rounded-lg p-5 hover:shadow-md transition-shadow"
              >
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center gap-3">
                    <FileText className="w-7 h-7 text-enterprise-teal" />
                    <div>
                      <h3 className="font-semibold text-slate-900">{report.name}</h3>
                      <p className="text-xs text-slate-600 mt-0.5">{report.description}</p>
                    </div>
                  </div>
                  <StatusBadge status={report.status} />
                </div>

                {report.lastGenerated && (
                  <div className="flex items-center gap-2 text-xs text-slate-500 mb-3">
                    <Calendar className="w-3.5 h-3.5" />
                    Created: {new Date(report.lastGenerated).toLocaleDateString()}
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => handleDownloadPack(report)}
                  className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-enterprise-teal text-white rounded hover:bg-enterprise-teal/90 transition-colors"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download Signed Evidence ZIP
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
