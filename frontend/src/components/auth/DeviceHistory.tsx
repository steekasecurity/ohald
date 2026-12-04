
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { useToast } from "@/hooks/use-toast";
import { authService } from "@/services/authService";
import { Monitor, Smartphone, Tablet, MapPin, Clock, X } from "lucide-react";

export const DeviceHistory = () => {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: devices = [], isLoading } = useQuery({
    queryKey: ['device-history'],
    queryFn: () => authService.getDeviceHistory().then(res => res.data),
  });

  const revokeMutation = useMutation({
    mutationFn: (deviceId: string) => authService.revokeDevice(deviceId),
    onSuccess: () => {
      toast({
        title: "Device revoked",
        description: "The device has been removed from your account.",
      });
      queryClient.invalidateQueries({ queryKey: ['device-history'] });
    },
    onError: () => {
      toast({
        title: "Revoke failed",
        description: "Failed to revoke device access. Please try again.",
        variant: "destructive",
      });
    },
  });

  // Mock data for demo
  const mockDevices = [
    {
      id: '1',
      name: 'MacBook Pro (Chrome)',
      type: 'desktop' as const,
      lastUsed: '2024-01-20T14:22:00Z',
      ipAddress: '192.168.1.100',
      location: 'San Francisco, CA',
      isCurrentDevice: true,
    },
    {
      id: '2',
      name: 'iPhone 15 Pro (Safari)',
      type: 'mobile' as const,
      lastUsed: '2024-01-19T16:45:00Z',
      ipAddress: '10.0.0.50',
      location: 'San Francisco, CA',
      isCurrentDevice: false,
    },
    {
      id: '3',
      name: 'iPad Air (Safari)',
      type: 'tablet' as const,
      lastUsed: '2024-01-15T10:30:00Z',
      ipAddress: '192.168.1.105',
      location: 'San Francisco, CA',
      isCurrentDevice: false,
    },
  ];

  const displayDevices = devices.length > 0 ? devices : mockDevices;

  const getDeviceIcon = (type: string) => {
    switch (type) {
      case 'mobile':
        return <Smartphone className="w-4 h-4" />;
      case 'tablet':
        return <Tablet className="w-4 h-4" />;
      default:
        return <Monitor className="w-4 h-4" />;
    }
  };

  if (isLoading) {
    return <div>Loading device history...</div>;
  }

  return (
    <Card>
      <CardContent className="p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Device</TableHead>
              <TableHead>Last Used</TableHead>
              <TableHead>Location</TableHead>
              <TableHead>IP Address</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="w-[100px]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {displayDevices.map((device) => (
              <TableRow key={device.id}>
                <TableCell>
                  <div className="flex items-center">
                    {getDeviceIcon(device.type)}
                    <div className="ml-2">
                      <div className="font-medium">{device.name}</div>
                      <div className="text-sm text-gray-500 capitalize">{device.type}</div>
                    </div>
                  </div>
                </TableCell>
                <TableCell>
                  <div className="flex items-center">
                    <Clock className="w-4 h-4 mr-2 text-gray-500" />
                    <div>
                      <div className="font-medium">
                        {new Date(device.lastUsed).toLocaleDateString()}
                      </div>
                      <div className="text-sm text-gray-500">
                        {new Date(device.lastUsed).toLocaleTimeString()}
                      </div>
                    </div>
                  </div>
                </TableCell>
                <TableCell>
                  <div className="flex items-center">
                    <MapPin className="w-4 h-4 mr-2 text-gray-500" />
                    {device.location}
                  </div>
                </TableCell>
                <TableCell className="font-mono text-sm">
                  {device.ipAddress}
                </TableCell>
                <TableCell>
                  {device.isCurrentDevice ? (
                    <Badge variant="default">Current Device</Badge>
                  ) : (
                    <Badge variant="secondary">Inactive</Badge>
                  )}
                </TableCell>
                <TableCell>
                  {!device.isCurrentDevice && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => revokeMutation.mutate(device.id)}
                      disabled={revokeMutation.isPending}
                    >
                      <X className="w-4 h-4" />
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
};
