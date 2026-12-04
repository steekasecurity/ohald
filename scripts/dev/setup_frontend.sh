#!/bin/bash

# This script initializes the frontend submodule.

# Replace the URL with the actual frontend repository URL.
FRONTEND_REPO_URL="https://github.com/example/lovable-frontend.git"

if [ -d "frontend" ] && [ -n "$(ls -A frontend)" ]; then
    echo "Frontend directory is not empty. Skipping submodule add."
else
    git submodule add -f $FRONTEND_REPO_URL frontend
fi

git submodule update --init --recursive
