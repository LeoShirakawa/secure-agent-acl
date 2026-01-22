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
Secure Agent with ACL Verification.

This package provides a security gatekeeper agent that requires user
authentication before providing access to confidential data. It uses
ADK's authentication framework to request and validate Bearer tokens.

Modules:
    agent: Agent definition and configuration
    tools: ACL-protected tool implementation
    deploy: Deployment script for Vertex AI Agent Engine
    client_verification: Testing script for verification
"""

from .agent import root_agent
from .tools import get_secure_data

__all__ = ["root_agent", "get_secure_data"]
__version__ = "1.0.0"
