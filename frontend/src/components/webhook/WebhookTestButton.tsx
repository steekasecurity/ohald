import { useState } from "react";
import { Send } from "lucide-react";
import { useToast } from "@/hooks/use-toast";

interface WebhookTestButtonProps {
  webhookUrl: string;
  webhookId?: string;
}

export const WebhookTestButton = ({ webhookUrl }: WebhookTestButtonProps) => {
  const [isTesting, setIsTesting] = useState(false);
  const { toast } = useToast();

  const handleValidateUrl = async () => {
    if (!webhookUrl) {
      toast({
        title: "Missing URL",
        description: "Enter an https:// webhook URL first.",
        variant: "destructive",
      });
      return;
    }
    setIsTesting(true);
    try {
      const parsed = new URL(webhookUrl);
      if (parsed.protocol !== "https:") {
        throw new Error("Outbound webhooks must use https://");
      }
      toast({
        title: "HTTPS Endpoint Validated",
        description: "Save this webhook to dispatch live signed test pings from the backend.",
      });
    } catch (err: any) {
      toast({
        title: "Invalid Webhook URL",
        description: err?.message || "Enter a valid https:// URL.",
        variant: "destructive",
      });
    } finally {
      setIsTesting(false);
    }
  };

  return (
    <button
      type="button"
      onClick={handleValidateUrl}
      disabled={isTesting || !webhookUrl}
      className="px-4 py-2 bg-enterprise-teal text-white rounded-lg hover:bg-enterprise-teal/90 disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
    >
      <Send className="w-4 h-4" />
      {isTesting ? "Checking..." : "Validate URL"}
    </button>
  );
};
