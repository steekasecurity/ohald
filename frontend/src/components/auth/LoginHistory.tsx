
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { authService } from "@/services/authService";
import { Shield, AlertTriangle, MapPin, Clock } from "lucide-react";

export const LoginHistory = () => {
  const { data: loginHistory = [], isLoading } = useQuery({
    queryKey: ['login-history'],
    queryFn: () => authService.getLoginHistory().then(res => res.data),
  });

  // Mock data for demo
  const mockHistory = [
    {
      id: '1',
      timestamp: '2024-01-20T14:22:00Z',
      ipAddress: '192.168.1.100',
      userAgent: 'Chrome 120.0.0.0 on macOS',
      location: 'San Francisco, CA',
      success: true,
      mfaUsed: true,
    },
    {
      id: '2',
      timestamp: '2024-01-19T16:45:00Z',
      ipAddress: '10.0.0.50',
      userAgent: 'Safari 17.2.1 on iPhone',
      location: 'San Francisco, CA',
      success: true,
      mfaUsed: false,
    },
    {
      id: '3',
      timestamp: '2024-01-18T09:15:00Z',
      ipAddress: '203.0.113.42',
      userAgent: 'Chrome 119.0.0.0 on Windows',
      location: 'Unknown',
      success: false,
      mfaUsed: false,
    },
  ];

  const displayHistory = loginHistory.length > 0 ? loginHistory : mockHistory;

  if (isLoading) {
    return <div>Loading login history...</div>;
  }

  return (
    <Card>
      <CardContent className="p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Time</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Location</TableHead>
              <TableHead>Device/Browser</TableHead>
              <TableHead>IP Address</TableHead>
              <TableHead>MFA</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {displayHistory.map((entry) => (
              <TableRow key={entry.id}>
                <TableCell>
                  <div className="flex items-center">
                    <Clock className="w-4 h-4 mr-2 text-gray-500" />
                    <div>
                      <div className="font-medium">
                        {new Date(entry.timestamp).toLocaleDateString()}
                      </div>
                      <div className="text-sm text-gray-500">
                        {new Date(entry.timestamp).toLocaleTimeString()}
                      </div>
                    </div>
                  </div>
                </TableCell>
                <TableCell>
                  <Badge variant={entry.success ? "default" : "destructive"}>
                    {entry.success ? "Success" : "Failed"}
                  </Badge>
                </TableCell>
                <TableCell>
                  <div className="flex items-center">
                    <MapPin className="w-4 h-4 mr-2 text-gray-500" />
                    {entry.location || "Unknown"}
                  </div>
                </TableCell>
                <TableCell className="max-w-[200px] truncate">
                  {entry.userAgent}
                </TableCell>
                <TableCell className="font-mono text-sm">
                  {entry.ipAddress}
                </TableCell>
                <TableCell>
                  {entry.mfaUsed ? (
                    <div className="flex items-center text-green-600">
                      <Shield className="w-4 h-4 mr-1" />
                      <span className="text-sm">Used</span>
                    </div>
                  ) : (
                    <div className="flex items-center text-amber-600">
                      <AlertTriangle className="w-4 h-4 mr-1" />
                      <span className="text-sm">Not used</span>
                    </div>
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
