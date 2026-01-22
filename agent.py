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
Secure Agent definition with ACL-protected tools.

This module defines an AI agent that acts as a security gatekeeper,
ensuring users are properly authenticated before accessing confidential data.
"""

from __future__ import annotations

import logging

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from .tools import get_secure_data

logger = logging.getLogger(__name__)

# System instruction for the security gatekeeper agent
SYSTEM_INSTRUCTION = """あなたはセキュリティゲートキーパーです。ユーザーが機密情報を求めた場合、必ずツールを使用して権限を確認してください。

重要なルール:
1. 独自の知識で機密情報を捏造してはいけません
2. ユーザーが機密データ、秘密情報、保護されたリソースへのアクセスを要求した場合は、必ず get_secure_data ツールを使用してください
3. ツールが認証待ちステータスを返した場合は、ユーザーに認証が必要であることを伝えてください
4. ツールがACLエラーを返した場合は、ユーザーに権限がないことを丁寧に伝えてください
5. ツールが機密データを返した場合のみ、その情報をユーザーに提供してください

You are a security gatekeeper. When users request confidential information, you must always use the tool to verify their permissions.

Important rules:
1. Never fabricate confidential information using your own knowledge
2. Always use the get_secure_data tool when users request access to confidential data, secrets, or protected resources
3. If the tool returns a pending authentication status, inform the user that authentication is required
4. If the tool returns an ACL error, politely inform the user that they don't have permission
5. Only provide the information to the user if the tool returns the confidential data
"""

# Create the FunctionTool from the get_secure_data function
secure_data_tool = FunctionTool(func=get_secure_data)

# Define the root agent
root_agent = LlmAgent(
    name="security_gatekeeper",
    model="gemini-2.5-flash",
    instruction=SYSTEM_INSTRUCTION,
    description="A security gatekeeper agent that verifies user permissions before providing access to confidential data.",
    tools=[secure_data_tool],
)

# For adk web compatibility
if __name__ == "__main__":
    logger.info("Security Gatekeeper Agent initialized")
    logger.info(f"Agent name: {root_agent.name}")
    logger.info(f"Model: {root_agent.model}")
    logger.info(f"Tools: {[t.name for t in root_agent.tools]}")
