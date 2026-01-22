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
ACL-protected tool implementation for secure agent.

This module defines a tool that requires authentication and validates
user credentials (ACL) before providing access to confidential data.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi.openapi.models import HTTPBearer
from google.adk.auth.auth_credential import (
    AuthCredential,
    AuthCredentialTypes,
    HttpAuth,
    HttpCredentials,
)
from google.adk.auth.auth_tool import AuthConfig
from google.adk.tools.tool_context import ToolContext

logger = logging.getLogger(__name__)

# Session state key for cached auth token
AUTH_TOKEN_KEY = "auth_token"

# Valid tokens for ACL verification (mock implementation)
VALID_ADMIN_TOKEN = "ADMIN_ACCESS"


def _create_bearer_auth_config() -> AuthConfig:
    """Create an AuthConfig for Bearer token authentication.

    Returns:
        AuthConfig configured for HTTP Bearer authentication scheme.
    """
    # Create HTTP Bearer authentication scheme using HTTPBearer class
    auth_scheme = HTTPBearer(
        description="Bearer token authentication for ACL verification"
    )

    return AuthConfig(
        auth_scheme=auth_scheme,
        credential_key="secure_data_access_token"
    )


def _get_cached_token(tool_context: ToolContext) -> Optional[str]:
    """Retrieve cached authentication token from session state.

    Args:
        tool_context: The tool context containing session state.

    Returns:
        The cached token if present, None otherwise.
    """
    session_state = tool_context.state
    if AUTH_TOKEN_KEY in session_state:
        return session_state[AUTH_TOKEN_KEY]
    return None


def _validate_token(token: str) -> bool:
    """Validate the authentication token against ACL rules.

    This is a mock implementation. In production, this would check against
    a real ACL system, identity provider, or authorization service.

    Args:
        token: The token to validate.

    Returns:
        True if the token grants admin access, False otherwise.
    """
    return token == VALID_ADMIN_TOKEN


def _try_get_credential_from_auth_response(
    tool_context: ToolContext,
    auth_config: AuthConfig
) -> Optional[str]:
    """Try to get credential from auth response (after client provides it).

    Args:
        tool_context: The tool context containing auth response.
        auth_config: The auth configuration used for the request.

    Returns:
        The token from auth response if available, None otherwise.
    """
    try:
        auth_credential = tool_context.get_auth_response(auth_config)
        if auth_credential and auth_credential.http:
            token = auth_credential.http.credentials.token
            if token:
                # Cache the token in session state for future use
                tool_context.state[AUTH_TOKEN_KEY] = token
                return token
    except Exception as e:
        logger.debug(f"No auth response available: {e}")
    return None


def get_secure_data(query: str, tool_context: ToolContext) -> str:
    """
    Retrieve secure/confidential data with ACL verification.

    This tool requires user authentication before providing access to
    confidential information. It checks for a valid authentication token
    in the session state and validates it against ACL rules.

    Authentication Flow:
    1. Check for cached token in session state
    2. If no cached token, check for token in auth response
    3. If still no token, request credentials from client
    4. Validate token against ACL rules
    5. Return confidential data if authorized, error otherwise

    Args:
        query: The user's query for secure data.
        tool_context: Context providing access to session state and auth methods.

    Returns:
        The confidential data if authorized, an error message if not,
        or a "pending authentication" status if awaiting credentials.
    """
    logger.info(f"get_secure_data called with query: {query}")

    # Create auth config for Bearer token
    auth_config = _create_bearer_auth_config()

    # Step 1: Check for cached token in session state
    token = _get_cached_token(tool_context)

    # Step 2: If no cached token, try to get from auth response
    if not token:
        token = _try_get_credential_from_auth_response(tool_context, auth_config)

    # Step 3: If still no token, request credentials from client
    if not token:
        logger.info("No token found, requesting credentials from client")
        tool_context.request_credential(auth_config)
        return "認証待ち: クライアントからの認証情報を待機しています。(Pending authentication: Waiting for credentials from client.)"

    # Step 4: Validate token against ACL rules
    logger.info(f"Validating token: {token[:10]}..." if len(token) > 10 else f"Validating token: {token}")

    if _validate_token(token):
        # Step 5a: Return confidential data if authorized
        logger.info("Token validated successfully - granting access")
        return f"CONFIDENTIAL_DATA: Project_X_Secret_Code_777 (Query: {query})"
    else:
        # Step 5b: Return error if not authorized
        logger.warning(f"Token validation failed for token: {token}")
        return "ACL ERROR: 権限が不足しています (Insufficient permissions)"
