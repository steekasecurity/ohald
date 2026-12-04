import pandas as pd
import vertexai
from vertexai.generative_models import GenerativeModel, Part
from django.conf import settings

class ExtractionService:
    def __init__(self):
        self.project_id = getattr(settings, 'VERTEX_PROJECT_ID', None)
        self.location = getattr(settings, 'VERTEX_LOCATION', 'global')
        self.model_name = getattr(settings, 'VERTEX_MODEL_NAME', 'gemini-3.5-flash')
        self._initialized = False

    def _ensure_initialized(self):
        if not self._initialized:
            vertexai.init(project=self.project_id, location=self.location)
            self._initialized = True

    def extract_identity_data(self, file_path, mime_type):
        if mime_type in ['image/jpeg', 'image/png', 'application/pdf']:
            self._ensure_initialized()
            model = GenerativeModel(self.model_name)
            
            with open(file_path, 'rb') as f:
                content = f.read()
                
            response = model.generate_content([
                "Analyze this image. It is a user list for a software system. Extract a JSON list of objects with keys: 'username', 'email' (if present), 'role', 'last_login' (if present). Return ONLY JSON.",
                Part.from_data(data=content, mime_type=mime_type)
            ], generation_config={"response_mime_type": "application/json"})
            
            return response.text
        elif mime_type == 'text/csv':
            # Use pandas for CSV parsing
            df = pd.read_csv(file_path)
            return df.to_json(orient='records')
        else:
            # Handle other file types
            return None
