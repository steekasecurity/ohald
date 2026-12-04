export const eventOptions = [
  {
    id: "campaign.completed",
    label: "Access Review Completed",
    description: "Sent when an access review or privileged admin review campaign is finalized",
  },
  {
    id: "identity.lifecycle_triggered",
    label: "Joiner / Mover / Leaver Event",
    description: "Sent when HRIS or Google Workspace triggers onboarding or offboarding",
  },
  {
    id: "*",
    label: "All Security & Governance Events (*)",
    description: "Subscribe this Slack, Teams, or SIEM endpoint to all events",
  },
];
