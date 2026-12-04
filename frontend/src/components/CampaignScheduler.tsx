import { useState } from "react";
import { Calendar, Clock, Repeat } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export interface SelectableSystem {
  id: string | number;
  name: string;
  type?: string;
  connector_type?: string;
  is_system_of_truth?: boolean;
  isSystemOfTruth?: boolean;
}

export interface CampaignScheduleDraft {
  frequency: "DAILY" | "WEEKLY" | "MONTHLY" | "QUARTERLY" | "SEMI_ANNUAL" | "";
  systemIds: Array<string | number>;
  startDate: string;
  startTime: string;
}

interface CampaignSchedulerProps {
  systems: SelectableSystem[];
  onScheduleChange: (schedule: CampaignScheduleDraft) => void;
}

export const CampaignScheduler = ({ systems, onScheduleChange }: CampaignSchedulerProps) => {
  const [frequency, setFrequency] = useState<CampaignScheduleDraft["frequency"]>("QUARTERLY");
  const [selectedSystemIds, setSelectedSystemIds] = useState<Array<string | number>>([]);
  const [startDate, setStartDate] = useState("");
  const [startTime, setStartTime] = useState("09:00");

  const targetableSystems = systems.filter(
    (sys) => !(sys.is_system_of_truth || sys.isSystemOfTruth)
  );

  const emit = (next: Partial<CampaignScheduleDraft>) => {
    const merged: CampaignScheduleDraft = {
      frequency,
      systemIds: selectedSystemIds,
      startDate,
      startTime,
      ...next,
    };
    onScheduleChange(merged);
  };

  const handleSystemToggle = (systemId: string | number) => {
    const exists = selectedSystemIds.some((id) => String(id) === String(systemId));
    const updated = exists
      ? selectedSystemIds.filter((id) => String(id) !== String(systemId))
      : [...selectedSystemIds, systemId];
    setSelectedSystemIds(updated);
    emit({ systemIds: updated });
  };

  const handleSelectAll = () => {
    const allSelected =
      targetableSystems.length > 0 && selectedSystemIds.length === targetableSystems.length;
    const updated = allSelected ? [] : targetableSystems.map((s) => s.id);
    setSelectedSystemIds(updated);
    emit({ systemIds: updated });
  };

  const handleFrequencyChange = (freq: CampaignScheduleDraft["frequency"]) => {
    setFrequency(freq);
    emit({ frequency: freq });
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center space-x-2">
            <Repeat className="w-5 h-5 text-enterprise-teal" />
            <span>Target Systems & Recurring Cadence</span>
          </CardTitle>
          {targetableSystems.length > 0 && (
            <Button type="button" variant="outline" size="sm" onClick={handleSelectAll}>
              {selectedSystemIds.length === targetableSystems.length
                ? "Clear Selection"
                : "Select All Systems"}
            </Button>
          )}
        </div>
        <CardDescription>
          Select connected SaaS, cloud, or Slack-reviewed systems to audit against your HRIS Source of Truth.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <div>
          <Label className="text-sm font-medium">Connected Target Systems</Label>
          <p className="text-xs text-slate-500 mb-3">
            Required for both immediate reviews and recurring schedules.
          </p>
          {targetableSystems.length === 0 ? (
            <div className="p-4 border border-dashed border-slate-300 rounded-lg text-sm text-slate-600">
              No target systems connected yet. Connect SaaS/cloud apps or set up a Disconnected App in System Connectors first.
            </div>
          ) : (
            <div className="grid md:grid-cols-2 gap-2.5">
              {targetableSystems.map((system) => {
                const checked = selectedSystemIds.some((id) => String(id) === String(system.id));
                return (
                  <label
                    key={String(system.id)}
                    className={`flex items-center space-x-3 p-3 border rounded-lg cursor-pointer transition-colors ${
                      checked
                        ? "border-enterprise-teal bg-red-50/40"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <Checkbox
                      checked={checked}
                      onCheckedChange={() => handleSystemToggle(system.id)}
                    />
                    <span className="text-sm font-medium text-slate-900">{system.name}</span>
                  </label>
                );
              })}
            </div>
          )}
        </div>

        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <Label htmlFor="frequency">Recurring Schedule Frequency</Label>
            <Select
              value={frequency}
              onValueChange={(val) =>
                handleFrequencyChange(val as CampaignScheduleDraft["frequency"])
              }
            >
              <SelectTrigger id="frequency">
                <SelectValue placeholder="Select frequency" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="DAILY">Daily</SelectItem>
                <SelectItem value="WEEKLY">Weekly (Recommended for Privileged)</SelectItem>
                <SelectItem value="MONTHLY">Monthly</SelectItem>
                <SelectItem value="QUARTERLY">Quarterly</SelectItem>
                <SelectItem value="SEMI_ANNUAL">Semi-Annual</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div>
            <Label htmlFor="start-date">First Scheduled Run (Optional)</Label>
            <div className="flex space-x-2">
              <div className="relative flex-1">
                <Calendar className="w-4 h-4 absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400" />
                <Input
                  id="start-date"
                  type="date"
                  value={startDate}
                  onChange={(e) => {
                    setStartDate(e.target.value);
                    emit({ startDate: e.target.value });
                  }}
                  className="pl-10"
                />
              </div>
              <div className="relative">
                <Clock className="w-4 h-4 absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400" />
                <Input
                  type="time"
                  value={startTime}
                  onChange={(e) => {
                    setStartTime(e.target.value);
                    emit({ startTime: e.target.value });
                  }}
                  className="pl-10 w-32"
                />
              </div>
            </div>
          </div>
        </div>

        {selectedSystemIds.length > 0 && (
          <div className="bg-emerald-50 p-3 rounded-lg border border-emerald-200">
            <p className="text-sm text-emerald-800">
              <strong>{selectedSystemIds.length}</strong> target system(s) selected: ready to run now or schedule <strong>{frequency}</strong>.
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
};
