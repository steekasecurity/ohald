
import { eventOptions } from "./eventOptions";

interface WebhookEventSelectorProps {
  selectedEvents: string[];
  onEventToggle: (eventId: string) => void;
}

export const WebhookEventSelector = ({ selectedEvents, onEventToggle }: WebhookEventSelectorProps) => {
  return (
    <div>
      <label className="block text-sm font-medium text-enterprise-text mb-4">
        Event Types to Monitor *
      </label>
      <div className="space-y-3">
        {eventOptions.map((event) => (
          <label
            key={event.id}
            className="flex items-start gap-3 p-3 border border-enterprise-gray rounded-lg hover:bg-gray-50 cursor-pointer"
          >
            <input
              type="checkbox"
              checked={selectedEvents.includes(event.id)}
              onChange={() => onEventToggle(event.id)}
              className="mt-1 w-4 h-4 text-enterprise-teal border-gray-300 rounded focus:ring-enterprise-teal"
            />
            <div>
              <div className="font-medium text-enterprise-text">{event.label}</div>
              <div className="text-sm text-gray-600">{event.description}</div>
            </div>
          </label>
        ))}
      </div>
    </div>
  );
};
