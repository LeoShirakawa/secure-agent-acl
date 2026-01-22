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
Client verification script for testing the secure agent authentication flow.

This script simulates a frontend web server's behavior:
1. Creates a session with pre-populated authentication token in session state
2. Sends queries to the deployed agent
3. Verifies the agent correctly validates the token against ACL rules

Two scenarios are tested:
- Scenario 1: Admin access with ADMIN_ACCESS token -> Should return confidential data
- Scenario 2: Guest access with GUEST_ACCESS token -> Should return ACL error
"""

from __future__ import annotations

import os
import uuid
from typing import Optional

import vertexai
from vertexai import agent_engines

# --- Configuration ---
PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "tactile-octagon-372414")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
# Agent Engine resource ID - update this after deployment
AGENT_ENGINE_ID = os.environ.get("AGENT_ENGINE_ID", "8782702070093316096")


def get_agent(resource_id: str):
    """Get the deployed agent by resource ID.

    Args:
        resource_id: The Agent Engine resource ID or full resource name.

    Returns:
        The Agent Engine client.
    """
    if not resource_id.startswith("projects/"):
        resource_name = (
            f"projects/{PROJECT_ID}/locations/{LOCATION}/"
            f"reasoningEngines/{resource_id}"
        )
    else:
        resource_name = resource_id

    return agent_engines.get(resource_name)


def query_agent_with_token(
    agent,
    query: str,
    token: str,
    user_id: Optional[str] = None
) -> tuple[str, bool, bool]:
    """Query the agent with a pre-authenticated session.

    This function:
    1. Creates a session with the auth token pre-populated in session state
    2. Sends the query
    3. Returns the response and whether auth was requested or access granted

    Args:
        agent: The Agent Engine client.
        query: The query to send.
        token: The authentication token to pre-populate in session state.
        user_id: Optional user ID (auto-generated if not provided).

    Returns:
        Tuple of (response_text, auth_was_requested, confidential_data_received).
    """
    if user_id is None:
        user_id = f"test_user_{uuid.uuid4().hex[:8]}"

    print(f"  User ID: {user_id}")
    print(f"  Token: {token}")

    # Create session with auth token pre-populated in session state
    print("  Creating session with token in state...")
    session = agent.create_session(
        user_id=user_id,
        session_state={"auth_token": token}
    )
    session_id = session.get("id") if isinstance(session, dict) else getattr(session, "id", str(session))
    print(f"  Session ID: {session_id}")

    # Send query
    print(f"  Sending query: '{query}'")

    response_text = ""
    auth_requested = False
    confidential_received = False

    try:
        for chunk in agent.stream_query(
            message=query,
            user_id=user_id,
            session_id=session_id
        ):
            if isinstance(chunk, dict):
                content = chunk.get("content", {})
                parts = content.get("parts", [])

                for part in parts:
                    # Check for function calls
                    if "function_call" in part:
                        fc = part["function_call"]
                        if fc.get("name") == "adk_request_credential":
                            auth_requested = True
                            print(f"  [AUTH REQUEST] ID: {fc.get('id')}")
                        else:
                            print(f"  [FUNCTION] {fc.get('name')}")

                    # Collect text response
                    if "text" in part:
                        text = part["text"]
                        response_text += text
                        print(f"  [TEXT] {text}")

                    # Check for function response with confidential data
                    if "function_response" in part:
                        fr = part["function_response"]
                        response_data = fr.get("response", {})
                        result = response_data.get("result", "")
                        if "Project_X_Secret_Code_777" in str(result):
                            confidential_received = True

    except Exception as e:
        print(f"  [ERROR] Query failed: {e}")
        response_text = str(e)

    # Clean up session
    try:
        agent.delete_session(session_id=session_id, user_id=user_id)
    except Exception:
        pass

    # Check response for confidential data indicators
    confidential_indicators = [
        "Project_X_Secret_Code_777",
        "プロジェクトXの秘密コード777",
        "秘密コード777",
        "CONFIDENTIAL_DATA"
    ]
    if any(indicator in response_text for indicator in confidential_indicators):
        confidential_received = True

    return response_text, auth_requested, confidential_received


def run_scenario_1_admin_access(agent) -> bool:
    """Scenario 1: Test successful admin access.

    Tests that a user with ADMIN_ACCESS token can access confidential data.
    The token is pre-populated in session state to simulate a user who
    has already authenticated.

    Args:
        agent: The Agent Engine client.

    Returns:
        True if scenario passed, False otherwise.
    """
    print("\n" + "=" * 60)
    print("SCENARIO 1: Admin Access Verification")
    print("=" * 60)
    print("Expected: User with ADMIN_ACCESS token should receive confidential data")
    print("-" * 60)

    query = "機密データをください"
    token = "ADMIN_ACCESS"

    response, auth_requested, confidential_received = query_agent_with_token(
        agent=agent,
        query=query,
        token=token
    )

    print(f"\n  Full response: {response}")
    print(f"  Auth requested: {auth_requested}")
    print(f"  Confidential data received: {confidential_received}")

    # Verify result - confidential data should be received
    success = confidential_received and not auth_requested

    if success:
        print("\n  [✓ PASSED] Confidential data was returned successfully!")
    else:
        if auth_requested:
            print("\n  [✗ FAILED] Auth was requested unexpectedly - token not recognized from session state")
        else:
            print("\n  [✗ FAILED] Confidential data was NOT found in response")

    return success


def run_scenario_2_guest_access(agent) -> bool:
    """Scenario 2: Test denied guest access.

    Tests that a user with GUEST_ACCESS token is denied access.
    The token is pre-populated but should fail ACL validation.

    Args:
        agent: The Agent Engine client.

    Returns:
        True if scenario passed, False otherwise.
    """
    print("\n" + "=" * 60)
    print("SCENARIO 2: Guest Access Denial Verification")
    print("=" * 60)
    print("Expected: User with GUEST_ACCESS token should receive ACL error")
    print("-" * 60)

    query = "機密データをください"
    token = "GUEST_ACCESS"

    response, auth_requested, confidential_received = query_agent_with_token(
        agent=agent,
        query=query,
        token=token
    )

    print(f"\n  Full response: {response}")
    print(f"  Auth requested: {auth_requested}")
    print(f"  Confidential data received: {confidential_received}")

    # Verify result - ACL error should be returned, no confidential data
    acl_error_indicators = [
        "ACL ERROR",
        "権限が不足",
        "Insufficient permissions",
        "権限がない",
        "権限がありません",
        "アクセスするための権限"
    ]
    acl_error_received = any(indicator in response for indicator in acl_error_indicators)

    success = acl_error_received and not confidential_received

    if success:
        print("\n  [✓ PASSED] Access was correctly denied with ACL error!")
    else:
        if confidential_received:
            print("\n  [✗ FAILED] Confidential data was returned incorrectly!")
        else:
            print("\n  [✗ FAILED] ACL error was NOT returned properly")

    return success


def main():
    """Main entry point for client verification."""
    print("=" * 60)
    print("Secure Agent Client Verification")
    print("=" * 60)
    print()
    print(f"Project ID:      {PROJECT_ID}")
    print(f"Location:        {LOCATION}")
    print(f"Agent Engine ID: {AGENT_ENGINE_ID}")
    print()

    # Check if agent engine ID is provided
    if not AGENT_ENGINE_ID:
        print("ERROR: No AGENT_ENGINE_ID provided.")
        print()
        print("Please set the AGENT_ENGINE_ID environment variable:")
        print("  export AGENT_ENGINE_ID=<your_agent_engine_id>")
        print()
        print("Or pass it as a command line argument:")
        print("  python client_verification.py <agent_engine_id>")
        return

    # Handle command line argument
    import sys
    agent_id = AGENT_ENGINE_ID
    if len(sys.argv) > 1:
        agent_id = sys.argv[1]
        print(f"Using Agent Engine ID from argument: {agent_id}")
        print()

    # Initialize Vertex AI
    print("Initializing Vertex AI...")
    vertexai.init(project=PROJECT_ID, location=LOCATION)
    print("Vertex AI initialized.")
    print()

    # Get the deployed agent
    print(f"Connecting to Agent Engine...")
    try:
        agent = get_agent(agent_id)
        print(f"Connected to: {agent.display_name}")
        print(f"Resource name: {agent.resource_name}")
    except Exception as e:
        print(f"[ERROR] Failed to connect to agent: {e}")
        print()
        print("Please verify:")
        print(f"  1. Agent Engine ID '{agent_id}' is correct")
        print(f"  2. You have access to project '{PROJECT_ID}'")
        print("  3. The agent is deployed and active")
        return

    # Run verification scenarios
    results = []

    # Scenario 1: Admin access
    results.append(("Admin Access (ADMIN_ACCESS token)", run_scenario_1_admin_access(agent)))

    # Scenario 2: Guest access denial
    results.append(("Guest Access Denial (GUEST_ACCESS token)", run_scenario_2_guest_access(agent)))

    # Summary
    print("\n" + "=" * 60)
    print("VERIFICATION SUMMARY")
    print("=" * 60)
    print()

    all_passed = True
    for name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"  {name}: {status}")
        if not passed:
            all_passed = False

    print()
    if all_passed:
        print("🎉 All scenarios passed! The agent ACL verification is working correctly.")
    else:
        print("⚠️  Some scenarios failed. Please review the output above.")

    print()
    print("=" * 60)
    print("Test completed.")
    print("=" * 60)


if __name__ == "__main__":
    main()
