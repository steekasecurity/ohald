
// API Configuration
// This module centralizes API configuration and validation

const getApiBaseUrl = (): string => {
  const envUrl = import.meta.env.VITE_API_BASE_URL;
  const defaultUrl = '/api';
  
  // Use environment variable if provided, otherwise fall back to default
  const baseUrl = envUrl || defaultUrl;
  
  // Log the configuration in development for debugging
  if (import.meta.env.DEV) {
    console.log('API Configuration:', {
      envUrl,
      baseUrl,
      source: envUrl ? 'environment variable' : 'default'
    });
  }
  
  return baseUrl;
};

// Validate URL format (basic validation)
const validateApiUrl = (url: string): boolean => {
  try {
    // Allow relative URLs (starting with /) or absolute URLs
    if (url.startsWith('/')) {
      return true;
    }
    
    // For absolute URLs, check if it's a valid URL
    new URL(url);
    return true;
  } catch {
    return false;
  }
};

const API_BASE_URL = getApiBaseUrl();

// Validate the configured URL
if (!validateApiUrl(API_BASE_URL)) {
  console.error('Invalid API base URL configured:', API_BASE_URL);
}

export { API_BASE_URL };
