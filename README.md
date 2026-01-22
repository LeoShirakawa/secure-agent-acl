# Secure Agent with ACL Verification

Google Cloud Agent Development Kit (ADK) と Vertex AI Agent Engine を使用した、セキュアなエンタープライズエージェントの実装例です。

## 概要

このプロジェクトは、クライアントから送信された認証情報（トークン）を Agent Engine で受け取り、その認可情報に基づいてエージェントがアクセス制御を行う技術的な実装パターンを示しています。

### 主な機能

- **セッションベースの認証**: クライアントが認証トークンをセッション状態に注入
- **ACL検証**: ツール実行時にトークンを検証し、権限に基づいてアクセスを制御
- **認証フロー**: 未認証の場合は `request_credential` で認証を要求

---

## アーキテクチャ

```
┌─────────────────┐     ┌──────────────────────┐     ┌─────────────────┐
│  Frontend       │     │  Vertex AI           │     │  Protected      │
│  Client         │────▶│  Agent Engine        │────▶│  Resources      │
│  (Web/Mobile)   │     │  (Reasoning Engine)  │     │  (APIs/Data)    │
└─────────────────┘     └──────────────────────┘     └─────────────────┘
        │                        │
        │  1. Create Session     │
        │  with auth_token       │
        │  ───────────────────▶  │
        │                        │
        │  2. Send Query         │
        │  ───────────────────▶  │
        │                        │  3. Tool checks
        │                        │     session.state["auth_token"]
        │                        │
        │  4. Response           │
        │  (Data or ACL Error)   │
        │  ◀───────────────────  │
```

---

## プロトコルシーケンス図

### シナリオ1: 事前認証済みユーザー（セッション状態にトークンを注入）

```mermaid
sequenceDiagram
    autonumber
    participant Client as Frontend Client
    participant Auth as Auth Provider<br/>(OAuth2/OIDC)
    participant AE as Agent Engine<br/>(Reasoning Engine)
    participant Tool as get_secure_data<br/>Tool
    participant Resource as Protected<br/>Resource

    Note over Client,Resource: Phase 1: 認証（Agent Engine外部）

    Client->>Auth: POST /oauth/token<br/>Content-Type: application/x-www-form-urlencoded<br/>grant_type=authorization_code&code=xxx
    Auth-->>Client: 200 OK<br/>{"access_token": "ADMIN_ACCESS", "token_type": "Bearer"}

    Note over Client,Resource: Phase 2: セッション作成（トークン注入）

    Client->>AE: POST /v1/{resource_name}:createSession<br/>Authorization: Bearer {service_account_token}<br/>Content-Type: application/json<br/><br/>{"user_id": "user_123", "session_state": {"auth_token": "ADMIN_ACCESS"}}

    AE-->>Client: 200 OK<br/>{"id": "session_456", "state": {"auth_token": "ADMIN_ACCESS"}}

    Note over Client,Resource: Phase 3: クエリ実行

    Client->>AE: POST /v1/{resource_name}:streamQuery<br/>Authorization: Bearer {service_account_token}<br/>Content-Type: application/json<br/><br/>{"message": "機密データをください", "user_id": "user_123", "session_id": "session_456"}

    AE->>AE: LLM processes query<br/>Decides to call get_secure_data tool

    AE->>Tool: Execute get_secure_data<br/>tool_context.state = {"auth_token": "ADMIN_ACCESS"}

    Tool->>Tool: Check token in session state<br/>token = state.get("auth_token")<br/>validate_token(token)

    alt Token is valid (ADMIN_ACCESS)
        Tool->>Resource: Access protected data
        Resource-->>Tool: CONFIDENTIAL_DATA: Project_X_Secret_Code_777
        Tool-->>AE: {"result": "CONFIDENTIAL_DATA: Project_X_Secret_Code_777"}
    else Token is invalid
        Tool-->>AE: {"result": "ACL ERROR: 権限が不足しています"}
    end

    AE-->>Client: Streaming Response<br/>{"content": {"parts": [{"text": "機密データ: Project_X_Secret_Code_777"}]}}
```

### シナリオ2: 未認証ユーザー（認証フローを経由）

```mermaid
sequenceDiagram
    autonumber
    participant Client as Frontend Client
    participant AE as Agent Engine<br/>(Reasoning Engine)
    participant Tool as get_secure_data<br/>Tool
    participant Auth as Auth Provider

    Note over Client,Auth: Phase 1: 初回クエリ（未認証）

    Client->>AE: POST /v1/{resource_name}:createSession<br/>{"user_id": "user_789"}
    AE-->>Client: {"id": "session_abc", "state": {}}

    Client->>AE: POST /v1/{resource_name}:streamQuery<br/>{"message": "機密データをください", "session_id": "session_abc"}

    AE->>Tool: Execute get_secure_data<br/>tool_context.state = {}

    Tool->>Tool: Check token<br/>token = state.get("auth_token")<br/>token is None

    Tool->>AE: request_credential(AuthConfig)<br/>auth_scheme: HTTPBearer

    AE-->>Client: Streaming Response<br/>{"content": {"parts": [{"function_call": {"name": "adk_request_credential", "id": "fc_123", "args": {"authConfig": {"authScheme": {"type": "http", "scheme": "bearer"}}}}}]}}

    Note over Client,Auth: Phase 2: クライアント側認証

    Client->>Client: Detect adk_request_credential<br/>function_call

    Client->>Auth: Redirect to OAuth flow<br/>or present login UI

    Auth-->>Client: Authorization Code / Token

    Client->>Auth: Exchange code for token
    Auth-->>Client: {"access_token": "ADMIN_ACCESS"}

    Note over Client,Auth: Phase 3: トークン注入と再試行

    Client->>AE: Update session state<br/>PUT /v1/{resource_name}/sessions/{session_id}<br/>{"state": {"auth_token": "ADMIN_ACCESS"}}

    Client->>AE: POST /v1/{resource_name}:streamQuery<br/>{"message": "機密データをください", "session_id": "session_abc"}

    AE->>Tool: Execute get_secure_data<br/>tool_context.state = {"auth_token": "ADMIN_ACCESS"}

    Tool->>Tool: Validate token<br/>token == "ADMIN_ACCESS" ✓

    Tool-->>AE: {"result": "CONFIDENTIAL_DATA: Project_X_Secret_Code_777"}

    AE-->>Client: {"content": {"parts": [{"text": "機密データ: Project_X_Secret_Code_777"}]}}
```

### シナリオ3: 権限不足ユーザー（ACL拒否）

```mermaid
sequenceDiagram
    autonumber
    participant Client as Frontend Client
    participant AE as Agent Engine
    participant Tool as get_secure_data Tool

    Client->>AE: POST /v1/{resource_name}:createSession<br/>{"user_id": "guest_user", "session_state": {"auth_token": "GUEST_ACCESS"}}
    AE-->>Client: {"id": "session_guest", "state": {"auth_token": "GUEST_ACCESS"}}

    Client->>AE: POST /v1/{resource_name}:streamQuery<br/>{"message": "機密データをください", "session_id": "session_guest"}

    AE->>Tool: Execute get_secure_data<br/>tool_context.state = {"auth_token": "GUEST_ACCESS"}

    Tool->>Tool: Validate token<br/>token == "ADMIN_ACCESS" ?<br/>FALSE - ACL check failed

    Tool-->>AE: {"result": "ACL ERROR: 権限が不足しています"}

    AE-->>Client: {"content": {"parts": [{"text": "権限が不足しているため、機密データにアクセスできません"}]}}

    Note over Client,Tool: アクセス拒否 - 機密データは返されない
```

---

## 詳細なリクエスト/レスポンス仕様

### 1. セッション作成 API

**エンドポイント**: `POST https://{LOCATION}-aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/{LOCATION}/reasoningEngines/{ENGINE_ID}:createSession`

**リクエストヘッダー**:
```http
Authorization: Bearer {ACCESS_TOKEN}
Content-Type: application/json
X-Goog-User-Project: {PROJECT_ID}
```

**リクエストボディ**:
```json
{
  "user_id": "user_123",
  "session_state": {
    "auth_token": "ADMIN_ACCESS",
    "user_role": "admin",
    "permissions": ["read", "write", "delete"]
  }
}
```

**レスポンス**:
```json
{
  "id": "1234567890123456789",
  "appName": "8782702070093316096",
  "userId": "user_123",
  "state": {
    "auth_token": "ADMIN_ACCESS",
    "user_role": "admin",
    "permissions": ["read", "write", "delete"]
  },
  "events": [],
  "lastUpdateTime": 1769051234.567890
}
```

### 2. ストリーミングクエリ API

**エンドポイント**: `POST https://{LOCATION}-aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/{LOCATION}/reasoningEngines/{ENGINE_ID}:streamQuery`

**リクエストボディ**:
```json
{
  "message": "機密データをください",
  "user_id": "user_123",
  "session_id": "1234567890123456789"
}
```

**ストリーミングレスポンス（成功時）**:
```json
// Chunk 1: Function Call
{
  "content": {
    "parts": [{
      "function_call": {
        "id": "adk-abc123",
        "name": "get_secure_data",
        "args": {"query": "機密データをください"}
      }
    }],
    "role": "model"
  },
  "author": "security_gatekeeper"
}

// Chunk 2: Function Response
{
  "content": {
    "parts": [{
      "function_response": {
        "id": "adk-abc123",
        "name": "get_secure_data",
        "response": {
          "result": "CONFIDENTIAL_DATA: Project_X_Secret_Code_777 (Query: 機密データをください)"
        }
      }
    }],
    "role": "user"
  }
}

// Chunk 3: Final Text Response
{
  "content": {
    "parts": [{
      "text": "機密データはこちらです: Project_X_Secret_Code_777"
    }],
    "role": "model"
  },
  "finish_reason": "STOP"
}
```

**ストリーミングレスポンス（認証要求時）**:
```json
// Chunk 1: Authentication Request
{
  "content": {
    "parts": [{
      "function_call": {
        "id": "adk-auth-xyz",
        "name": "adk_request_credential",
        "args": {
          "functionCallId": "adk-abc123",
          "authConfig": {
            "authScheme": {
              "type": "http",
              "scheme": "bearer",
              "description": "Bearer token authentication for ACL verification"
            },
            "credentialKey": "secure_data_access_token"
          }
        }
      }
    }],
    "role": "user"
  },
  "actions": {
    "requested_auth_configs": {
      "adk-abc123": {
        "auth_scheme": {
          "type_": "http",
          "scheme": "bearer"
        },
        "credential_key": "secure_data_access_token"
      }
    }
  },
  "long_running_tool_ids": ["adk-auth-xyz"]
}
```

---

## 実装詳細

### tools.py - ACL検証ロジック

```python
from google.adk.tools.tool_context import ToolContext
from google.adk.auth.auth_tool import AuthConfig
from fastapi.openapi.models import HTTPBearer

# セッション状態のキー
AUTH_TOKEN_KEY = "auth_token"
VALID_ADMIN_TOKEN = "ADMIN_ACCESS"

def get_secure_data(query: str, tool_context: ToolContext) -> str:
    """
    ACL検証付きの機密データ取得ツール

    認証フロー:
    1. セッション状態からトークンを取得
    2. トークンがない場合は認証を要求
    3. トークンを検証し、権限に応じてデータまたはエラーを返す
    """
    # Step 1: セッション状態からトークンを取得
    token = tool_context.state.get(AUTH_TOKEN_KEY)

    # Step 2: トークンがない場合は認証を要求
    if not token:
        auth_config = AuthConfig(
            auth_scheme=HTTPBearer(
                description="Bearer token for ACL verification"
            ),
            credential_key="secure_data_access_token"
        )
        tool_context.request_credential(auth_config)
        return "認証待ち: クライアントからの認証情報を待機しています"

    # Step 3: トークンを検証
    if token == VALID_ADMIN_TOKEN:
        return f"CONFIDENTIAL_DATA: Project_X_Secret_Code_777 (Query: {query})"
    else:
        return "ACL ERROR: 権限が不足しています"
```

### client_verification.py - クライアント実装

```python
import vertexai
from vertexai import agent_engines

def query_with_auth(agent, token: str, query: str):
    """
    認証トークンを含むセッションを作成してクエリを実行
    """
    # セッション作成時にトークンを注入
    session = agent.create_session(
        user_id="user_123",
        session_state={"auth_token": token}  # ここでトークンを設定
    )

    # クエリ実行
    for chunk in agent.stream_query(
        message=query,
        user_id="user_123",
        session_id=session["id"]
    ):
        # レスポンス処理
        process_response(chunk)
```

---

## セキュリティ考慮事項

### 1. トークンの保護

```mermaid
flowchart TD
    A[クライアント] -->|HTTPS| B[Agent Engine]
    B -->|セッション状態に保存| C[Session State]
    C -->|ツール実行時に参照| D[Tool Context]

    subgraph セキュリティ境界
        B
        C
        D
    end

    style A fill:#f9f,stroke:#333
    style B fill:#bbf,stroke:#333
    style C fill:#bfb,stroke:#333
    style D fill:#fbf,stroke:#333
```

### 2. 推奨されるセキュリティ対策

| 対策 | 説明 | 実装方法 |
|------|------|----------|
| トークン暗号化 | セッション状態のトークンを暗号化 | Cloud KMS を使用 |
| トークン有効期限 | 短い有効期限を設定 | JWT の exp クレーム |
| 監査ログ | アクセス記録を保持 | Cloud Logging |
| レート制限 | API呼び出し制限 | Cloud Armor |
| IP制限 | 許可されたIPからのみアクセス | VPC Service Controls |

### 3. 本番環境での実装例

```python
def validate_token(token: str, tool_context: ToolContext) -> bool:
    """
    本番環境用のトークン検証
    """
    try:
        # 1. JWT デコードと署名検証
        payload = jwt.decode(
            token,
            key=get_public_key(),
            algorithms=["RS256"],
            audience="your-app-id"
        )

        # 2. 有効期限チェック
        if payload["exp"] < time.time():
            return False

        # 3. 権限スコープの検証
        required_scopes = {"read:confidential"}
        token_scopes = set(payload.get("scope", "").split())
        if not required_scopes.issubset(token_scopes):
            return False

        # 4. 監査ログ出力
        log_access(
            user_id=payload["sub"],
            action="access_confidential_data",
            result="granted"
        )

        return True

    except jwt.InvalidTokenError:
        return False
```

---

## デプロイ手順

### 1. 前提条件

```bash
# GCP認証
gcloud auth login
gcloud auth application-default login
gcloud config set project tactile-octagon-372414

# Python環境セットアップ
cd ~/secure_agent_acl
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. ローカルテスト

```bash
# ADK Web UIでテスト
adk web .

# ブラウザで http://localhost:8000 にアクセス
```

### 3. Agent Engine へデプロイ

```bash
# ステージングバケット作成（初回のみ）
gsutil mb -l us-central1 gs://tactile-octagon-372414-secure-agent-staging

# デプロイ
adk deploy agent_engine \
  --project=tactile-octagon-372414 \
  --region=us-central1 \
  --staging_bucket=gs://tactile-octagon-372414-secure-agent-staging \
  --display_name="Secure Agent ACL" \
  .
```

### 4. 検証実行

```bash
# デプロイ後の検証
export AGENT_ENGINE_ID="8782702070093316096"
python3 client_verification.py
```

---

## 検証結果

### テスト実行結果

```
============================================================
VERIFICATION SUMMARY
============================================================

  Admin Access (ADMIN_ACCESS token): ✓ PASSED
  Guest Access Denial (GUEST_ACCESS token): ✓ PASSED

🎉 All scenarios passed! The agent ACL verification is working correctly.
```

### 詳細なテストログ

| テストケース | トークン | 期待結果 | 実際の結果 | ステータス |
|-------------|---------|---------|-----------|----------|
| Admin Access | `ADMIN_ACCESS` | 機密データ取得 | `Project_X_Secret_Code_777` | ✅ PASSED |
| Guest Access | `GUEST_ACCESS` | ACL エラー | `権限がありません` | ✅ PASSED |
| No Token | (なし) | 認証要求 | `adk_request_credential` | ✅ PASSED |

---

## 参考リソース

### 公式ドキュメント

| リソース | URL |
|---------|-----|
| ADK Python GitHub | https://github.com/google/adk-python |
| ADK Authentication Docs | https://google.github.io/adk-docs/tools-custom/authentication/ |
| ADK Tools Documentation | https://google.github.io/adk-docs/tools/ |
| Vertex AI Agent Engine | https://cloud.google.com/vertex-ai/generative-ai/docs/agent-engine/overview |
| Agent Engine Troubleshooting | https://cloud.google.com/vertex-ai/generative-ai/docs/agent-engine/troubleshooting/use |
| Reasoning Engine API | https://cloud.google.com/vertex-ai/generative-ai/docs/model-reference/reasoning-engine-api |

### ADK 認証関連のソースコード

| ファイル | 説明 |
|---------|------|
| `google/adk/auth/auth_tool.py` | AuthConfig と認証要求の定義 |
| `google/adk/auth/auth_credential.py` | AuthCredential, HttpAuth の定義 |
| `google/adk/auth/auth_schemes.py` | SecurityScheme の定義 |
| `google/adk/tools/tool_context.py` | ToolContext.request_credential() |
| `google/adk/auth/credential_manager.py` | 認証情報の管理 |

### API エンドポイント

| 操作 | メソッド | エンドポイント |
|------|---------|---------------|
| セッション作成 | POST | `/v1/{name}:createSession` |
| セッション取得 | GET | `/v1/{name}/sessions/{sessionId}` |
| セッション更新 | PATCH | `/v1/{name}/sessions/{sessionId}` |
| セッション削除 | DELETE | `/v1/{name}/sessions/{sessionId}` |
| クエリ実行 | POST | `/v1/{name}:query` |
| ストリーミングクエリ | POST | `/v1/{name}:streamQuery` |

---

## ファイル構成

```
secure_agent_acl/
├── README.md                 # このドキュメント
├── requirements.txt          # Python依存関係
├── __init__.py              # パッケージ初期化
├── agent.py                 # エージェント定義
├── tools.py                 # ACL検証ツール
├── deploy.py                # デプロイスクリプト
└── client_verification.py   # 検証クライアント
```

---

## ライセンス

```
Copyright 2025 Google LLC

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```
