use reqwest::{Client, Url, header::CONTENT_TYPE};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::fmt;
use std::time::Duration;
use thiserror::Error;

const MAX_ITEMS_PER_PUSH: usize = 100;
const MAX_PAYLOAD_BYTES: usize = 16 * 1024;
const REQUEST_TIMEOUT: Duration = Duration::from_secs(15);

#[derive(Debug, Error)]
pub enum SyncError {
    #[error("sync server URL must use https (or http://localhost for local testing)")]
    InvalidServerUrl,
    #[error("invalid sync item: {0}")]
    InvalidItem(&'static str),
    #[error("request failed: {0}")]
    Http(String),
    #[error("server returned HTTP {status}: {message}")]
    Server { status: u16, message: String },
    #[error("invalid server response: {0}")]
    Decode(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum SyncItemKind {
    Link,
    Queue,
    Category,
    Rule,
    Appearance,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncItem {
    pub kind: SyncItemKind,
    pub item_id: String,
    #[serde(default)]
    pub payload: Value,
    #[serde(default)]
    pub deleted: bool,
    #[serde(default)]
    pub updated_at: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub revision: Option<u64>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncUser {
    pub id: String,
    pub email: String,
    #[serde(default)]
    pub device_name: String,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncAuthResponse {
    pub token: String,
    pub expires_at: u64,
    pub user: SyncUser,
}

impl fmt::Debug for SyncAuthResponse {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("SyncAuthResponse")
            .field("token", &"<redacted>")
            .field("expires_at", &self.expires_at)
            .field("user", &self.user)
            .finish()
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncPushResponse {
    pub ok: bool,
    pub accepted: usize,
    pub latest_revision: u64,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncPullResponse {
    pub items: Vec<SyncItem>,
    pub latest_revision: u64,
    pub has_more: bool,
}

/// Validates and normalizes the sync server base URL (origin only).
pub fn validate_server_url(raw: &str) -> Result<String, SyncError> {
    let url = Url::parse(raw.trim()).map_err(|_| SyncError::InvalidServerUrl)?;
    if !url.username().is_empty() || url.password().is_some() {
        return Err(SyncError::InvalidServerUrl);
    }
    let is_local = matches!(url.host_str(), Some("localhost" | "127.0.0.1" | "::1"));
    match url.scheme() {
        "https" => {}
        "http" if is_local => {}
        _ => return Err(SyncError::InvalidServerUrl),
    }
    let host = url.host_str().ok_or(SyncError::InvalidServerUrl)?;
    let origin = match url.port() {
        Some(port) => format!("{}://{host}:{port}", url.scheme()),
        None => format!("{}://{host}", url.scheme()),
    };
    Ok(origin)
}

fn is_forbidden_key(key: &str) -> bool {
    matches!(
        key.to_ascii_lowercase().as_str(),
        "cookie"
            | "cookies"
            | "password"
            | "passwd"
            | "authorization"
            | "auth"
            | "token"
            | "access_token"
            | "refresh_token"
            | "secret"
            | "headers"
            | "credential"
            | "credentials"
    )
}

fn contains_forbidden_key(value: &Value, depth: usize) -> bool {
    if depth > 8 {
        return true;
    }
    match value {
        Value::Object(map) => map
            .iter()
            .any(|(k, v)| is_forbidden_key(k) || contains_forbidden_key(v, depth + 1)),
        Value::Array(items) => items
            .iter()
            .any(|item| contains_forbidden_key(item, depth + 1)),
        _ => false,
    }
}

/// Ensures a sync item contains only safe, non-secret metadata before it leaves the device.
pub fn validate_sync_item(item: &SyncItem) -> Result<(), SyncError> {
    let id = item.item_id.trim();
    if id.is_empty() || id.len() > 128 || id.chars().any(char::is_control) {
        return Err(SyncError::InvalidItem("invalid item_id"));
    }
    if item.deleted {
        return Ok(());
    }
    if !item.payload.is_object() {
        return Err(SyncError::InvalidItem("payload must be a JSON object"));
    }
    if contains_forbidden_key(&item.payload, 0) {
        return Err(SyncError::InvalidItem(
            "payload contains forbidden secret field",
        ));
    }
    if item.kind == SyncItemKind::Link {
        let raw_url = item
            .payload
            .get("url")
            .and_then(Value::as_str)
            .ok_or(SyncError::InvalidItem("link payload requires url"))?;
        let parsed = Url::parse(raw_url)
            .map_err(|_| SyncError::InvalidItem("link url must be a valid URL"))?;
        if !matches!(parsed.scheme(), "http" | "https") {
            return Err(SyncError::InvalidItem("link url must use http or https"));
        }
        if !parsed.username().is_empty() || parsed.password().is_some() {
            return Err(SyncError::InvalidItem(
                "link url must not contain credentials",
            ));
        }
    }
    let encoded = serde_json::to_vec(&item.payload)
        .map_err(|_| SyncError::InvalidItem("payload is not valid JSON"))?;
    if encoded.len() > MAX_PAYLOAD_BYTES {
        return Err(SyncError::InvalidItem("payload exceeds 16 KB limit"));
    }
    Ok(())
}

/// Client for the Ratatoskr Cloudflare Workers + D1 safe metadata sync API.
pub struct SyncClient {
    base_url: String,
    http: Client,
}

impl SyncClient {
    pub fn new(server_url: &str) -> Result<Self, SyncError> {
        let base_url = validate_server_url(server_url)?;
        let http = Client::builder()
            .timeout(REQUEST_TIMEOUT)
            .build()
            .map_err(|error| SyncError::Http(error.to_string()))?;
        Ok(Self { base_url, http })
    }

    pub async fn register(
        &self,
        email: &str,
        password: &str,
        device_name: &str,
    ) -> Result<SyncAuthResponse, SyncError> {
        let body = serde_json::json!({
            "email": email,
            "password": password,
            "deviceName": device_name,
        });
        self.post_json("/auth/register", None, &body).await
    }

    pub async fn login(
        &self,
        email: &str,
        password: &str,
        device_name: &str,
    ) -> Result<SyncAuthResponse, SyncError> {
        let body = serde_json::json!({
            "email": email,
            "password": password,
            "deviceName": device_name,
        });
        self.post_json("/auth/login", None, &body).await
    }

    pub async fn logout(&self, token: &str) -> Result<(), SyncError> {
        let _: Value = self
            .post_json("/auth/logout", Some(token), &serde_json::json!({}))
            .await?;
        Ok(())
    }

    pub async fn me(&self, token: &str) -> Result<SyncUser, SyncError> {
        self.get_json("/auth/me", token).await
    }

    pub async fn push(
        &self,
        token: &str,
        items: &[SyncItem],
    ) -> Result<SyncPushResponse, SyncError> {
        if items.is_empty() || items.len() > MAX_ITEMS_PER_PUSH {
            return Err(SyncError::InvalidItem("push batch must have 1..=100 items"));
        }
        for item in items {
            validate_sync_item(item)?;
        }
        let body = serde_json::json!({ "items": items });
        self.post_json("/sync/push", Some(token), &body).await
    }

    pub async fn pull(
        &self,
        token: &str,
        since: u64,
        limit: usize,
    ) -> Result<SyncPullResponse, SyncError> {
        let clamped = limit.clamp(1, 500);
        let path = format!("/sync/pull?since={since}&limit={clamped}");
        self.get_json(&path, token).await
    }

    async fn get_json<T: for<'de> Deserialize<'de>>(
        &self,
        path: &str,
        token: &str,
    ) -> Result<T, SyncError> {
        let url = format!("{}{path}", self.base_url);
        let response = self
            .http
            .get(&url)
            .bearer_auth(token)
            .send()
            .await
            .map_err(|error| SyncError::Http(error.to_string()))?;
        Self::decode_response(response).await
    }

    async fn post_json<T: for<'de> Deserialize<'de>>(
        &self,
        path: &str,
        token: Option<&str>,
        body: &Value,
    ) -> Result<T, SyncError> {
        let url = format!("{}{path}", self.base_url);
        let payload =
            serde_json::to_vec(body).map_err(|error| SyncError::Decode(error.to_string()))?;
        let mut request = self
            .http
            .post(&url)
            .header(CONTENT_TYPE, "application/json")
            .body(payload);
        if let Some(token) = token {
            request = request.bearer_auth(token);
        }
        let response = request
            .send()
            .await
            .map_err(|error| SyncError::Http(error.to_string()))?;
        Self::decode_response(response).await
    }

    async fn decode_response<T: for<'de> Deserialize<'de>>(
        response: reqwest::Response,
    ) -> Result<T, SyncError> {
        let status = response.status();
        let bytes = response
            .bytes()
            .await
            .map_err(|error| SyncError::Http(error.to_string()))?;
        if !status.is_success() {
            let message = serde_json::from_slice::<Value>(&bytes)
                .ok()
                .and_then(|val| val.get("error").and_then(Value::as_str).map(str::to_owned))
                .unwrap_or_else(|| status.canonical_reason().unwrap_or("error").to_owned());
            return Err(SyncError::Server {
                status: status.as_u16(),
                message,
            });
        }
        serde_json::from_slice(&bytes).map_err(|error| SyncError::Decode(error.to_string()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn validates_sync_server_urls() {
        assert_eq!(
            validate_server_url("https://sync.ratatoskr.example/path").unwrap(),
            "https://sync.ratatoskr.example"
        );
        assert_eq!(
            validate_server_url("http://localhost:8787").unwrap(),
            "http://localhost:8787"
        );
        assert!(validate_server_url("http://sync.example.com").is_err());
        assert!(validate_server_url("https://user:pass@sync.example.com").is_err());
        assert!(validate_server_url("ftp://sync.example.com").is_err());
    }

    #[test]
    fn rejects_secret_fields_and_unsafe_links() {
        let bad_secret = SyncItem {
            kind: SyncItemKind::Link,
            item_id: "1".to_owned(),
            payload: serde_json::json!({ "url": "https://example.com/a.zip", "cookie": "s=1" }),
            deleted: false,
            updated_at: 100,
            revision: None,
        };
        assert!(validate_sync_item(&bad_secret).is_err());

        let nested_secret = SyncItem {
            kind: SyncItemKind::Rule,
            item_id: "2".to_owned(),
            payload: serde_json::json!({ "meta": { "authorization": "Bearer abc" } }),
            deleted: false,
            updated_at: 100,
            revision: None,
        };
        assert!(validate_sync_item(&nested_secret).is_err());

        let bad_url = SyncItem {
            kind: SyncItemKind::Link,
            item_id: "3".to_owned(),
            payload: serde_json::json!({ "url": "https://user:pass@example.com/a.zip" }),
            deleted: false,
            updated_at: 100,
            revision: None,
        };
        assert!(validate_sync_item(&bad_url).is_err());

        let good_link = SyncItem {
            kind: SyncItemKind::Link,
            item_id: "4".to_owned(),
            payload: serde_json::json!({ "url": "https://example.com/a.zip", "title": "A" }),
            deleted: false,
            updated_at: 100,
            revision: None,
        };
        assert!(validate_sync_item(&good_link).is_ok());

        let tombstone = SyncItem {
            kind: SyncItemKind::Link,
            item_id: "4".to_owned(),
            payload: Value::Null,
            deleted: true,
            updated_at: 101,
            revision: None,
        };
        assert!(validate_sync_item(&tombstone).is_ok());
    }

    #[test]
    fn redacts_session_token_in_debug() {
        let auth = SyncAuthResponse {
            token: "super-secret-token".to_owned(),
            expires_at: 123,
            user: SyncUser {
                id: "u1".to_owned(),
                email: "user@example.com".to_owned(),
                device_name: "Windows".to_owned(),
            },
        };
        let rendered = format!("{auth:?}");
        assert!(!rendered.contains("super-secret-token"));
        assert!(rendered.contains("<redacted>"));
    }
}
