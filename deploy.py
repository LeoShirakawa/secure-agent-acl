# Copyright 2025 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Deployment script for the Secure Agent with ACL verification.

This script deploys the security gatekeeper agent to Vertex AI Agent Engine
(Reasoning Engine) for production use.
"""

from __future__ import annotations

import os
import sys

import vertexai
from vertexai import agent_engines
from vertexai.preview import reasoning_engines

# Import the agent
from agent import root_agent

# --- Deployment Configuration ---
# Environment variables with defaults for the project specified in CLAUDE.md
PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "tactile-octagon-372414")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
STAGING_BUCKET = os.environ.get(
    "STAGING_BUCKET",
    f"gs://{PROJECT_ID}-secure-agent-staging"
)
DISPLAY_NAME = os.environ.get("DISPLAY_NAME", "Secure Agent with ACL Verification")
DESCRIPTION = "A security gatekeeper agent that requires user authentication before providing access to confidential data."

# Requirements for remote deployment
DEPLOYMENT_REQUIREMENTS = [
    "google-adk>=1.0.0",
    "google-cloud-aiplatform[adk,agent_engines]>=1.55.0",
    "pydantic>=2.0.0",
    "fastapi>=0.100.0",
]


def main():
    """Deploy the secure agent to Vertex AI Agent Engine."""
    print("=" * 60)
    print("Secure Agent Deployment to Vertex AI Agent Engine")
    print("=" * 60)
    print()

    # Display configuration
    print("Configuration:")
    print(f"  Project ID:      {PROJECT_ID}")
    print(f"  Location:        {LOCATION}")
    print(f"  Staging Bucket:  {STAGING_BUCKET}")
    print(f"  Display Name:    {DISPLAY_NAME}")
    print()

    # Initialize Vertex AI
    print(f"Initializing Vertex AI for project '{PROJECT_ID}' in '{LOCATION}'...")
    vertexai.init(
        project=PROJECT_ID,
        location=LOCATION,
        staging_bucket=STAGING_BUCKET
    )
    print("Vertex AI initialized successfully.")
    print()

    # Wrap agent in AdkApp
    print("Wrapping agent in AdkApp...")
    app = reasoning_engines.AdkApp(
        agent=root_agent,
        enable_tracing=True,
    )
    print("AdkApp created successfully.")
    print()

    # Deploy to Agent Engine
    print(f"Deploying Agent Engine with display name: '{DISPLAY_NAME}'")
    print(f"Requirements: {DEPLOYMENT_REQUIREMENTS}")
    print()
    print("Starting deployment (this may take several minutes)...")
    print()

    try:
        remote_app = agent_engines.create(
            display_name=DISPLAY_NAME,
            agent_engine=app,
            requirements=DEPLOYMENT_REQUIREMENTS,
            extra_packages=[
                "agent.py",
                "tools.py",
            ],
            description=DESCRIPTION,
        )

        print()
        print("=" * 60)
        print("DEPLOYMENT SUCCESSFUL!")
        print("=" * 60)
        print()
        print("Deployment Details:")
        print(f"  Resource Name:   {remote_app.resource_name}")
        print(f"  Display Name:    {remote_app.display_name}")
        print()
        print("To use this agent, save the resource name above.")
        print()
        print("Example usage:")
        print('  from vertexai import agent_engines')
        print(f'  agent = agent_engines.get("{remote_app.resource_name}")')
        print('  response = agent.query(message="機密データをください", user_id="test_user")')
        print()

        return remote_app

    except Exception as e:
        print()
        print("=" * 60)
        print("DEPLOYMENT FAILED!")
        print("=" * 60)
        print()
        print(f"Error: {e}")
        print()
        print("Troubleshooting tips:")
        print("1. Ensure the staging bucket exists:")
        print(f"   gsutil mb {STAGING_BUCKET}")
        print()
        print("2. Verify your authentication:")
        print("   gcloud auth application-default login")
        print()
        print("3. Check project permissions:")
        print(f"   gcloud config set project {PROJECT_ID}")
        print()
        raise


if __name__ == "__main__":
    main()
