
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Upload, Cloud, Database } from "lucide-react";
import { useState } from "react";

interface CSVDataSourceProps {
  onSourceChange: (source: any) => void;
}

export const CSVDataSource = ({ onSourceChange }: CSVDataSourceProps) => {
  const [sourceType, setSourceType] = useState<string>("");
  const [csvUrl, setCsvUrl] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);

  const handleSourceTypeChange = (type: string) => {
    setSourceType(type);
    onSourceChange({ type, url: csvUrl, file: csvFile });
  };

  const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    setCsvFile(file || null);
    onSourceChange({ type: sourceType, url: csvUrl, file });
  };

  const handleUrlChange = (url: string) => {
    setCsvUrl(url);
    onSourceChange({ type: sourceType, url, file: csvFile });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center space-x-2">
          <Database className="w-5 h-5" />
          <span>CSV Data Source</span>
        </CardTitle>
        <CardDescription>
          Configure CSV data source for user access information
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <Label htmlFor="source-type">Source Type</Label>
          <Select value={sourceType} onValueChange={handleSourceTypeChange}>
            <SelectTrigger>
              <SelectValue placeholder="Select CSV source type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="upload">Upload CSV File</SelectItem>
              <SelectItem value="gcs">Google Cloud Storage</SelectItem>
              <SelectItem value="s3">Amazon S3</SelectItem>
              <SelectItem value="url">Direct URL</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {sourceType === "upload" && (
          <div>
            <Label htmlFor="csv-file">Upload CSV File</Label>
            <div className="flex items-center space-x-2">
              <Input
                id="csv-file"
                type="file"
                accept=".csv"
                onChange={handleFileUpload}
                className="flex-1"
              />
              <Button variant="outline" size="sm">
                <Upload className="w-4 h-4 mr-2" />
                Browse
              </Button>
            </div>
            {csvFile && (
              <p className="text-sm text-gray-600 mt-1">
                Selected: {csvFile.name}
              </p>
            )}
          </div>
        )}

        {(sourceType === "gcs" || sourceType === "s3" || sourceType === "url") && (
          <div>
            <Label htmlFor="csv-url">
              {sourceType === "gcs" ? "GCS Bucket URL" : 
               sourceType === "s3" ? "S3 Bucket URL" : 
               "CSV File URL"}
            </Label>
            <div className="flex items-center space-x-2">
              <Input
                id="csv-url"
                type="url"
                placeholder={
                  sourceType === "gcs" ? "gs://bucket-name/path/to/file.csv" :
                  sourceType === "s3" ? "s3://bucket-name/path/to/file.csv" :
                  "https://example.com/data.csv"
                }
                value={csvUrl}
                onChange={(e) => handleUrlChange(e.target.value)}
                className="flex-1"
              />
              <Button variant="outline" size="sm">
                <Cloud className="w-4 h-4 mr-2" />
                Test
              </Button>
            </div>
          </div>
        )}

        {sourceType && (
          <div className="bg-blue-50 p-3 rounded-lg">
            <p className="text-sm text-blue-800">
              <strong>Expected CSV Format:</strong> User ID, Name, Department, Role, System Access, Last Activity Date
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
};
