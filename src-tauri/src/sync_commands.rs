use crate::AppState;
use dm_core::sync::{SyncClient, SyncItem, SyncItemKind};
use serde::Serialize;
use serde_json::json;
use tauri::{AppHandle, Manager, State};
use tokio::sync::Mutex;

const DEFAULT_SYNC_URL: &str = "https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev";
const MAX_PUSH_LINKS: usize = 100;

/// In-memory sync session state. The opaque bearer token is never written to
/// disk or logged, matching the repository security rules.
#[derive(Default)]
pub struct SyncState {
    session: Mutex<Option<SyncSession>>,
}

struct SyncSession {
    server_url: String,
    token: String,
    email: String,
    revision: u64,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncStatusResponse {
    pub connected: bool,
    pub server_url: String,
    pub email: Option<String>,
    pub revision: u64,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SyncRunResponse {
    pub pushed: usize,
    pub pulled: usize,
    pub latest_revision: u64,
}

fn status_from(session: Option<&SyncSession>) -> SyncStatusResponse {
    match session {
        Some(active) => SyncStatusResponse {
            connected: true,
            server_url: active.server_url.clone(),
            email: Some(active.email.clone()),
            revision: active.revision,
        },
        None => SyncStatusResponse {
            connected: false,
            server_url: DEFAULT_SYNC_URL.to_owned(),
            email: None,
            revision: 0,
        },
    }
}

#[tauri::command]
pub async fn sync_status(state: State<'_, SyncState>) -> Result<SyncStatusResponse, String> {
    let guard = state.session.lock().await;
    Ok(status_from(guard.as_ref()))
}

#[tauri::command]
pub async fn sync_register(
    server_url: String,
    email: String,
    password: String,
    state: State<'_, SyncState>,
) -> Result<SyncStatusResponse, String> {
    let client = SyncClient::new(&server_url).map_err(|error| error.to_string())?;
    let auth = client
        .register(&email, &password, "Desktop")
        .await
        .map_err(|error| error.to_string())?;
    let normalized =
        dm_core::sync::validate_server_url(&server_url).map_err(|error| error.to_string())?;
    let mut guard = state.session.lock().await;
    *guard = Some(SyncSession {
        server_url: normalized,
        token: auth.token,
        email: auth.user.email,
        revision: 0,
    });
    Ok(status_from(guard.as_ref()))
}

#[tauri::command]
pub async fn sync_login(
    server_url: String,
    email: String,
    password: String,
    state: State<'_, SyncState>,
) -> Result<SyncStatusResponse, String> {
    let client = SyncClient::new(&server_url).map_err(|error| error.to_string())?;
    let auth = client
        .login(&email, &password, "Desktop")
        .await
        .map_err(|error| error.to_string())?;
    let normalized =
        dm_core::sync::validate_server_url(&server_url).map_err(|error| error.to_string())?;
    let mut guard = state.session.lock().await;
    *guard = Some(SyncSession {
        server_url: normalized,
        token: auth.token,
        email: auth.user.email,
        revision: 0,
    });
    Ok(status_from(guard.as_ref()))
}

#[tauri::command]
pub async fn sync_logout(state: State<'_, SyncState>) -> Result<SyncStatusResponse, String> {
    let previous = state.session.lock().await.take();
    if let Some(session) = previous {
        if let Ok(client) = SyncClient::new(&session.server_url) {
            let _ = client.logout(&session.token).await;
        }
    }
    Ok(status_from(None))
}

#[tauri::command]
pub async fn sync_now(
    app: AppHandle,
    state: State<'_, SyncState>,
) -> Result<SyncRunResponse, String> {
    let (server_url, token, since) = {
        let guard = state.session.lock().await;
        let Some(session) = guard.as_ref() else {
            return Err("not signed in".to_owned());
        };
        (
            session.server_url.clone(),
            session.token.clone(),
            session.revision,
        )
    };
    let client = SyncClient::new(&server_url).map_err(|error| error.to_string())?;

    let app_state = app.state::<AppState>();
    let downloads = app_state
        .storage
        .list_downloads()
        .map_err(|error| error.to_string())?;
    let items: Vec<SyncItem> = downloads
        .into_iter()
        .filter(|item| {
            dm_core::sync::validate_sync_item(&SyncItem {
                kind: SyncItemKind::Link,
                item_id: item.id.clone(),
                payload: json!({ "url": item.source_url }),
                deleted: false,
                updated_at: item.created_at.max(0) as u64,
                revision: None,
            })
            .is_ok()
        })
        .take(MAX_PUSH_LINKS)
        .map(|item| SyncItem {
            kind: SyncItemKind::Link,
            item_id: item.id,
            payload: json!({ "url": item.source_url, "title": item.filename }),
            deleted: false,
            updated_at: item.created_at.max(0) as u64,
            revision: None,
        })
        .collect();

    let pushed = if items.is_empty() {
        0
    } else {
        let result = client
            .push(&token, &items)
            .await
            .map_err(|error| error.to_string())?;
        result.accepted
    };

    let pulled = client
        .pull(&token, since, 200)
        .await
        .map_err(|error| error.to_string())?;
    let latest_revision = pulled.latest_revision;
    let pulled_count = pulled.items.len();

    let mut guard = state.session.lock().await;
    if let Some(session) = guard.as_mut() {
        if session.token == token {
            session.revision = latest_revision;
        }
    }

    Ok(SyncRunResponse {
        pushed,
        pulled: pulled_count,
        latest_revision,
    })
}
