#!/bin/bash
ENV_FILE="backend/.env"

if [ ! -f "$ENV_FILE" ]; then
    echo "Creating .env from example..."
    cp backend/.env.example "$ENV_FILE"
fi

# Remove old entries to prevent duplicates
sed -i '' '/VERTEX_LOCATION/d' "$ENV_FILE"
sed -i '' '/VERTEX_MODEL_NAME/d' "$ENV_FILE"

# Append new config
echo "" >> "$ENV_FILE"
echo "# Vertex AI" >> "$ENV_FILE"
echo "VERTEX_LOCATION=global" >> "$ENV_FILE"
echo "VERTEX_MODEL_NAME=gemini-2.5-flash-lite" >> "$ENV_FILE"

echo "Updated $ENV_FILE. Please RESTART your Django server."
