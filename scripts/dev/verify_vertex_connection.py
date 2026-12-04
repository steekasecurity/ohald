import argparse
import sys
import vertexai
from vertexai.generative_models import GenerativeModel

def test_connection(project_id, location, model_name):
    print(f"Initializing Vertex AI with project={project_id}, location={location}...")
    try:
        vertexai.init(project=project_id, location=location)
        
        # List models to help debug 404s
        print("Available Gemini Models:")
        from vertexai.preview.generative_models import GenerativeModel
        # There isn't a direct list_models in GenerativeModel class easily accessible in all versions,
        # but we can try to just use the model.
        
        model = GenerativeModel(model_name)
        
        print(f"Sending test prompt to {model_name}...")
        response = model.generate_content("Hello, Vertex AI! Are you working?")
        
        print("\nResponse Received:")
        print("-" * 20)
        print(response.text)
        print("-" * 20)
        print("\nSuccess! Your Vertex AI connection is correctly configured.")
        
    except Exception as e:
        print(f"\nError: Connection failed.")
        print(f"Details: {e}")
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify Vertex AI connection.")
    parser.add_argument("--project", required=True, help="Google Cloud Project ID")
    parser.add_argument("--location", default="global", help="Vertex AI location (default: global)")
    parser.add_argument("--model", default="gemini-2.5-flash-lite", help="Model name (default: gemini-2.5-flash-lite)")
    
    args = parser.parse_args()
    test_connection(args.project, args.location, args.model)
