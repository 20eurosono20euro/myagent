//! Autenticazione nativa del guscio (ADR-0022, ADR-0024).
//!
//! - `native_bootstrap`: legge `$XDG_RUNTIME_DIR/myagentd/bootstrap.json` (0600)
//!   e chiama `POST /auth/bootstrap` sul listener admin. Il segreto non lascia
//!   mai il processo; il refresh token viene tenuto nel vault nativo (memoria +
//!   keyring OS) e **non** torna alla WebView. Alla WebView arriva solo
//!   l'access token a breve scadenza.
//! - `native_step_up`: legge `admin-token.json` (0600, TTL lato backend) e
//!   chiama `POST /auth/step-up` con l'access token admin fornito dal JS;
//!   restituisce solo `{reauthenticated, authenticated_at, admin_recent_until}`.
//! - `native_refresh`: usa il refresh token del vault/keyring e chiama
//!   `POST /auth/refresh` sul listener operatore, ruotandolo nel keyring.
//! - `keyring_save_session` / `keyring_load_session` / `keyring_clear_session`:
//!   persistenza del solo refresh token nel Secret Service. Il load non
//!   restituisce mai il refresh token: indica solo se una sessione esiste.
//!
//! Nessun segreto viene scritto su file, loggato o serializzato verso la
//! WebView; il keyring non ha fallback in chiaro.

use crate::config;
use crate::error::NativeError;
use crate::state::AppState;
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::io::Read;
use std::path::{Path, PathBuf};
#[cfg(test)]
use std::time::Duration;
use tauri::State;

/// Dimensione massima dei file segreti nella runtime dir (JSON piccoli).
const MAX_SECRET_FILE_BYTES: u64 = 8 * 1024;
/// Lunghezza massima dei messaggi di errore/avviso restituiti alla UI.
const MAX_MESSAGE_CHARS: usize = 400;

pub const KEYRING_SERVICE: &str = "dev.myagent.desktop";
pub const KEYRING_REFRESH_KEY: &str = "refresh_token";
pub const KEYRING_DEVICE_KEY: &str = "device_id";

// =========================================================================
// Contesto (base URL + runtime dir + client HTTP), iniettabile nei test
// =========================================================================
#[derive(Clone)]
pub struct NativeContext {
    pub http: reqwest::Client,
    pub admin_base_url: String,
    pub operator_base_url: String,
    pub runtime_dir: PathBuf,
}

impl NativeContext {
    /// Contesto per i comandi che parlano col listener admin.
    pub fn for_admin(http: reqwest::Client) -> Result<Self, NativeError> {
        Ok(Self {
            http,
            admin_base_url: config::admin_base_url()?,
            operator_base_url: config::operator_base_url()?,
            runtime_dir: config::runtime_dir()?,
        })
    }

    /// Contesto per i comandi che parlano col listener operatore.
    pub fn for_operator(http: reqwest::Client) -> Result<Self, NativeError> {
        Ok(Self {
            http,
            // Non usato da refresh; se l'override admin è invalido non blocca.
            admin_base_url: config::admin_base_url().unwrap_or_default(),
            operator_base_url: config::operator_base_url()?,
            runtime_dir: config::runtime_dir()?,
        })
    }
}

// =========================================================================
// File segreti nella runtime dir (0600, proprietario = utente corrente)
// =========================================================================
fn read_private_json(path: &Path, label: &str) -> Result<Map<String, Value>, NativeError> {
    let missing_code = format!("{label}_file_missing");
    let insecure_code = format!("{label}_file_insecure");
    let unreadable_code = format!("{label}_file_unreadable");
    let invalid_code = format!("{label}_file_invalid");

    let link_meta = match std::fs::symlink_metadata(path) {
        Ok(meta) => meta,
        Err(err) if err.kind() == std::io::ErrorKind::NotFound => {
            return Err(NativeError::new(
                &missing_code,
                format!(
                    "File {} non trovato: avvia myagentd e riprova (la runtime dir dell'utente è condivisa con il guscio).",
                    path.display()
                ),
            ));
        }
        Err(err) => {
            return Err(NativeError::new(
                &unreadable_code,
                format!("Impossibile leggere {}: {err}", path.display()),
            ));
        }
    };
    if link_meta.file_type().is_symlink() {
        return Err(NativeError::new(
            &insecure_code,
            format!(
                "{} è un symlink: sono ammessi solo file regolari 0600.",
                path.display()
            ),
        ));
    }
    if !link_meta.file_type().is_file() {
        return Err(NativeError::new(
            &insecure_code,
            format!("{} non è un file regolare.", path.display()),
        ));
    }

    // Apertura senza seguire symlink e validazione su fstat (niente TOCTOU).
    let mut options = std::fs::OpenOptions::new();
    options.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(libc::O_NOFOLLOW);
    }
    let mut file = match options.open(path) {
        Ok(file) => file,
        Err(err) if err.kind() == std::io::ErrorKind::NotFound => {
            return Err(NativeError::new(
                &missing_code,
                format!("File {} non trovato.", path.display()),
            ));
        }
        Err(err) => {
            return Err(NativeError::new(
                &unreadable_code,
                format!("Impossibile aprire {}: {err}", path.display()),
            ));
        }
    };
    let meta = file.metadata().map_err(|err| {
        NativeError::new(
            &unreadable_code,
            format!(
                "Impossibile leggere i metadati di {}: {err}",
                path.display()
            ),
        )
    })?;
    if !meta.is_file() {
        return Err(NativeError::new(
            &insecure_code,
            format!("{} non è un file regolare.", path.display()),
        ));
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let expected_uid = config::current_euid();
        if meta.uid() != expected_uid {
            return Err(NativeError::new(
                &insecure_code,
                format!(
                    "{} è di un altro utente (uid {}): atteso l'utente corrente ({}).",
                    path.display(),
                    meta.uid(),
                    expected_uid
                ),
            ));
        }
        let mode = meta.mode() & 0o777;
        if mode & 0o077 != 0 {
            return Err(NativeError::new(
                &insecure_code,
                format!(
                    "{} ha permessi {:04o}: attesi 0600 (nessun accesso di gruppo o altri).",
                    path.display(),
                    mode
                ),
            ));
        }
    }
    if meta.len() > MAX_SECRET_FILE_BYTES {
        return Err(NativeError::new(
            &invalid_code,
            format!(
                "{} è troppo grande (massimo {} byte).",
                path.display(),
                MAX_SECRET_FILE_BYTES
            ),
        ));
    }
    let mut content = String::new();
    file.by_ref()
        .take(MAX_SECRET_FILE_BYTES + 1)
        .read_to_string(&mut content)
        .map_err(|err| {
            NativeError::new(
                &unreadable_code,
                format!("Impossibile leggere {}: {err}", path.display()),
            )
        })?;
    let value: Value = serde_json::from_str(&content).map_err(|_| {
        NativeError::new(
            &invalid_code,
            format!("Contenuto di {} non valido (JSON atteso).", path.display()),
        )
    })?;
    value.as_object().cloned().ok_or_else(|| {
        NativeError::new(
            &invalid_code,
            format!(
                "Contenuto di {} non valido (oggetto JSON atteso).",
                path.display()
            ),
        )
    })
}

fn token_is_well_formed(value: &str, max_len: usize) -> bool {
    !value.is_empty() && value.len() <= max_len && value.bytes().all(|b| b.is_ascii_graphic())
}

fn secret_field(
    map: &Map<String, Value>,
    field: &str,
    label: &str,
    max_len: usize,
) -> Result<String, NativeError> {
    let value = map.get(field).and_then(Value::as_str).unwrap_or_default();
    if !token_is_well_formed(value, max_len) {
        return Err(NativeError::new(
            &format!("{label}_file_invalid"),
            format!("Campo '{field}' mancante o non valido nel file {label}."),
        ));
    }
    Ok(value.to_string())
}

/// Legge il segreto di bootstrap monouso (0600). Non viene mai loggato.
pub fn read_bootstrap_secret(runtime_dir: &Path) -> Result<String, NativeError> {
    let path = config::bootstrap_file_path(runtime_dir);
    let map = read_private_json(&path, "bootstrap")?;
    secret_field(&map, "secret", "bootstrap", 512)
}

/// Legge il token monouso di step-up admin (0600). Non viene mai loggato.
pub fn read_admin_reauth_token(runtime_dir: &Path) -> Result<String, NativeError> {
    let path = config::admin_token_file_path(runtime_dir);
    let map = read_private_json(&path, "admin_token")?;
    secret_field(&map, "token", "admin_token", 256)
}

// =========================================================================
// Keyring OS (Secret Service su Linux, tramite libdbus)
// =========================================================================
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoredSession {
    pub refresh_token: String,
    pub device_id: Option<String>,
}

fn keyring_message(err: &keyring::Error) -> String {
    let text = format!("Keyring OS non disponibile: {err}");
    text.chars().take(MAX_MESSAGE_CHARS).collect()
}

/// Salva refresh token e device id nel keyring (nessun file in chiaro).
pub fn keyring_store(refresh_token: &str, device_id: Option<&str>) -> Result<(), String> {
    let refresh_entry = keyring::Entry::new(KEYRING_SERVICE, KEYRING_REFRESH_KEY)
        .map_err(|e| keyring_message(&e))?;
    refresh_entry
        .set_password(refresh_token)
        .map_err(|e| keyring_message(&e))?;
    let device_entry = keyring::Entry::new(KEYRING_SERVICE, KEYRING_DEVICE_KEY)
        .map_err(|e| keyring_message(&e))?;
    match device_id {
        Some(id) if !id.is_empty() => {
            device_entry
                .set_password(id)
                .map_err(|e| keyring_message(&e))?;
        }
        _ => {
            if let Err(keyring::Error::NoEntry) = device_entry.delete_credential() {
                // niente da rimuovere
            }
        }
    }
    Ok(())
}

/// Carica la sessione dal keyring; `Ok(None)` se non c'è nulla di salvato.
pub fn keyring_load() -> Result<Option<StoredSession>, String> {
    let refresh_entry = keyring::Entry::new(KEYRING_SERVICE, KEYRING_REFRESH_KEY)
        .map_err(|e| keyring_message(&e))?;
    let refresh_token = match refresh_entry.get_password() {
        Ok(token) => token,
        Err(keyring::Error::NoEntry) => return Ok(None),
        Err(err) => return Err(keyring_message(&err)),
    };
    if !token_is_well_formed(&refresh_token, 512) {
        return Err(
            "Sessione nel keyring non valida: rimuovila e ripeti bootstrap/pairing.".to_string(),
        );
    }
    let device_id = match keyring::Entry::new(KEYRING_SERVICE, KEYRING_DEVICE_KEY) {
        Ok(entry) => match entry.get_password() {
            Ok(id) if !id.is_empty() && id.len() <= 80 => Some(id),
            _ => None,
        },
        Err(_) => None,
    };
    Ok(Some(StoredSession {
        refresh_token,
        device_id,
    }))
}

/// Rimuove la sessione dal keyring (ignora l'assenza delle voci).
pub fn keyring_clear() -> Result<(), String> {
    for key in [KEYRING_REFRESH_KEY, KEYRING_DEVICE_KEY] {
        let entry = keyring::Entry::new(KEYRING_SERVICE, key).map_err(|e| keyring_message(&e))?;
        match entry.delete_credential() {
            Ok(()) | Err(keyring::Error::NoEntry) => {}
            Err(err) => return Err(keyring_message(&err)),
        }
    }
    Ok(())
}

// =========================================================================
// HTTP verso i listener (solo loopback per l'admin)
// =========================================================================
fn truncate_message(text: &str) -> String {
    text.chars().take(MAX_MESSAGE_CHARS).collect()
}

fn problem_error(status: u16, body: &str) -> NativeError {
    let parsed: Option<Value> = serde_json::from_str(body).ok();
    let backend_code = parsed
        .as_ref()
        .and_then(|v| v.get("code"))
        .and_then(Value::as_str)
        .map(str::to_string);
    let detail = parsed
        .as_ref()
        .and_then(|v| v.get("detail").or_else(|| v.get("title")))
        .and_then(Value::as_str)
        .map(str::to_string);
    let message = detail
        .filter(|d| !d.trim().is_empty())
        .map(|d| truncate_message(d.trim()))
        .unwrap_or_else(|| format!("Il servizio ha risposto con HTTP {status}."));
    NativeError::backend("backend_error", message, backend_code, Some(status))
}

async fn post_json(
    ctx: &NativeContext,
    base_url: &str,
    path: &str,
    bearer: Option<&str>,
    body: &Value,
) -> Result<Value, NativeError> {
    let url = format!("{}{}", base_url.trim_end_matches('/'), path);
    let mut request = ctx
        .http
        .post(&url)
        .header("Accept", "application/json")
        .json(body);
    if let Some(token) = bearer {
        request = request.bearer_auth(token);
    }
    let response = request.send().await.map_err(|err| {
        let code = if err.is_timeout() {
            "network_timeout"
        } else {
            "network_error"
        };
        NativeError::new(
            code,
            "Impossibile contattare myagentd. Verifica che il servizio sia attivo e riprova.",
        )
    })?;
    let status = response.status();
    let text = response.text().await.map_err(|_| {
        NativeError::new("invalid_response", "Risposta non leggibile dal servizio.")
    })?;
    if !status.is_success() {
        return Err(problem_error(status.as_u16(), &text));
    }
    if text.trim().is_empty() {
        return Ok(Value::Null);
    }
    serde_json::from_str(&text).map_err(|_| {
        NativeError::new(
            "invalid_response",
            "Il servizio ha restituito una risposta non JSON.",
        )
    })
}

// =========================================================================
// Payload e risultati
// =========================================================================
#[derive(Debug, Clone, Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct BootstrapRequest {
    #[serde(default)]
    pub device: Option<DeviceRegistration>,
}

#[derive(Debug, Clone, Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DeviceRegistration {
    #[serde(default)]
    pub name: Option<String>,
    #[serde(default)]
    pub platform: Option<String>,
    #[serde(default)]
    pub app_version: Option<String>,
}

fn validate_text_field(
    value: &str,
    field: &str,
    min_len: usize,
    max_len: usize,
) -> Result<(), NativeError> {
    let count = value.chars().count();
    if count < min_len
        || count > max_len
        || value.chars().any(|c| c.is_control())
        || value.trim().is_empty()
    {
        return Err(NativeError::new(
            "invalid_argument",
            format!("Campo '{field}' non valido (lunghezza {min_len}-{max_len}, senza caratteri di controllo)."),
        ));
    }
    Ok(())
}

impl DeviceRegistration {
    fn into_payload(self) -> Result<Value, NativeError> {
        let name = self.name.unwrap_or_else(|| "desktop-locale".to_string());
        let platform = self.platform.unwrap_or_else(|| "linux".to_string());
        let app_version = self
            .app_version
            .unwrap_or_else(|| env!("CARGO_PKG_VERSION").to_string());
        validate_text_field(&name, "device.name", 1, 100)?;
        validate_text_field(&platform, "device.platform", 1, 32)?;
        validate_text_field(&app_version, "device.app_version", 1, 64)?;
        Ok(json!({
            "name": name,
            "platform": platform,
            "app_version": app_version,
        }))
    }
}

#[derive(Deserialize)]
struct AuthTokensResponse {
    #[serde(default)]
    device_id: Option<String>,
    access_token: String,
    refresh_token: String,
    #[serde(default)]
    token_type: Option<String>,
    #[serde(default)]
    expires_in: Option<u64>,
    #[serde(default)]
    server_version: Option<String>,
}

fn validate_tokens(tokens: AuthTokensResponse) -> Result<AuthTokensResponse, NativeError> {
    if !token_is_well_formed(&tokens.access_token, 512)
        || !token_is_well_formed(&tokens.refresh_token, 512)
    {
        return Err(NativeError::new(
            "invalid_response",
            "Il servizio ha restituito token mancanti o non validi.",
        ));
    }
    Ok(tokens)
}

#[derive(Debug, Clone, Serialize)]
pub struct NativeBootstrapResult {
    pub device_id: String,
    /// Access token a breve scadenza per le chiamate della WebView.
    pub access_token: String,
    pub token_type: String,
    pub expires_in: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub server_version: Option<String>,
    /// True se il refresh token è stato salvato nel keyring OS.
    pub refresh_persisted: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub warning: Option<String>,
}

/// Risultato interno del bootstrap: il refresh token NON è serializzabile
/// verso la WebView, resta nel vault del guscio.
pub struct BootstrapOutcome {
    pub result: NativeBootstrapResult,
    pub refresh_token: String,
    pub device_id: String,
}

impl std::fmt::Debug for BootstrapOutcome {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("BootstrapOutcome")
            .field("result", &self.result)
            .field("refresh_token", &"[redacted]")
            .field("device_id", &self.device_id)
            .finish()
    }
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct StepUpRequest {
    /// Access token admin corrente, già in memoria nel client JS.
    pub access_token: String,
}

/// Unica forma restituita alla WebView dallo step-up.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct NativeStepUpResult {
    pub reauthenticated: bool,
    pub authenticated_at: String,
    pub admin_recent_until: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct NativeRefreshResult {
    /// Nuovo access token; il refresh token ruotato resta nel guscio.
    pub access_token: String,
    pub token_type: String,
    pub expires_in: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub device_id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub server_version: Option<String>,
    pub refresh_persisted: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub warning: Option<String>,
}

pub struct RefreshOutcome {
    pub result: NativeRefreshResult,
    pub refresh_token: String,
    pub device_id: Option<String>,
}

impl std::fmt::Debug for RefreshOutcome {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("RefreshOutcome")
            .field("result", &self.result)
            .field("refresh_token", &"[redacted]")
            .field("device_id", &self.device_id)
            .finish()
    }
}

// =========================================================================
// Operazioni (testabili senza Tauri)
// =========================================================================
/// Bootstrap: legge il segreto dal file 0600, chiama l'admin listener e
/// restituisce l'access token; il refresh token esce solo in `BootstrapOutcome`.
pub async fn perform_bootstrap(
    ctx: &NativeContext,
    request: &BootstrapRequest,
) -> Result<BootstrapOutcome, NativeError> {
    let secret = read_bootstrap_secret(&ctx.runtime_dir)?;
    let device = request.device.clone().unwrap_or_default().into_payload()?;
    let body = json!({ "bootstrap_secret": secret, "device": device });
    let value = post_json(ctx, &ctx.admin_base_url, "/auth/bootstrap", None, &body).await?;
    let tokens: AuthTokensResponse = serde_json::from_value(value).map_err(|_| {
        NativeError::new(
            "invalid_response",
            "Risposta di bootstrap non valida dal servizio.",
        )
    })?;
    let tokens = validate_tokens(tokens)?;
    let device_id = tokens
        .device_id
        .as_deref()
        .filter(|id| !id.is_empty() && id.len() <= 80)
        .ok_or_else(|| {
            NativeError::new(
                "invalid_response",
                "Risposta di bootstrap senza device_id valido.",
            )
        })?
        .to_string();
    Ok(BootstrapOutcome {
        result: NativeBootstrapResult {
            device_id: device_id.clone(),
            access_token: tokens.access_token,
            token_type: tokens.token_type.unwrap_or_else(|| "Bearer".to_string()),
            expires_in: tokens.expires_in.unwrap_or(0),
            server_version: tokens.server_version,
            refresh_persisted: false,
            warning: None,
        },
        refresh_token: tokens.refresh_token,
        device_id,
    })
}

/// Step-up: legge il token monouso 0600 e chiama l'admin listener con
/// l'access token admin del JS; il token monouso non torna mai indietro.
pub async fn perform_step_up(
    ctx: &NativeContext,
    access_token: &str,
) -> Result<NativeStepUpResult, NativeError> {
    if !token_is_well_formed(access_token, 512) {
        return Err(NativeError::new(
            "invalid_argument",
            "Access token admin mancante o non valido.",
        ));
    }
    let reauth_token = read_admin_reauth_token(&ctx.runtime_dir)?;
    let body = json!({ "reauth_token": reauth_token });
    let value = post_json(
        ctx,
        &ctx.admin_base_url,
        "/auth/step-up",
        Some(access_token),
        &body,
    )
    .await?;
    let result: NativeStepUpResult = serde_json::from_value(value).map_err(|_| {
        NativeError::new(
            "invalid_response",
            "Risposta di step-up non valida dal servizio.",
        )
    })?;
    if result.authenticated_at.is_empty()
        || result.admin_recent_until.is_empty()
        || result.authenticated_at.len() > 64
        || result.admin_recent_until.len() > 64
    {
        return Err(NativeError::new(
            "invalid_response",
            "Risposta di step-up incompleta dal servizio.",
        ));
    }
    Ok(NativeStepUpResult {
        reauthenticated: result.reauthenticated,
        authenticated_at: result.authenticated_at,
        admin_recent_until: result.admin_recent_until,
    })
}

/// Refresh sul listener operatore; ruota il refresh token.
pub async fn perform_refresh(
    ctx: &NativeContext,
    refresh_token: &str,
) -> Result<RefreshOutcome, NativeError> {
    if !token_is_well_formed(refresh_token, 512) {
        return Err(NativeError::new(
            "no_session",
            "Nessuna sessione valida da rinnovare.",
        ));
    }
    let body = json!({ "refresh_token": refresh_token });
    let value = post_json(ctx, &ctx.operator_base_url, "/auth/refresh", None, &body).await?;
    let tokens: AuthTokensResponse = serde_json::from_value(value).map_err(|_| {
        NativeError::new(
            "invalid_response",
            "Risposta di refresh non valida dal servizio.",
        )
    })?;
    let tokens = validate_tokens(tokens)?;
    Ok(RefreshOutcome {
        result: NativeRefreshResult {
            access_token: tokens.access_token,
            token_type: tokens.token_type.unwrap_or_else(|| "Bearer".to_string()),
            expires_in: tokens.expires_in.unwrap_or(0),
            device_id: tokens.device_id.clone(),
            server_version: tokens.server_version,
            refresh_persisted: false,
            warning: None,
        },
        refresh_token: tokens.refresh_token,
        device_id: tokens.device_id,
    })
}

// =========================================================================
// Comandi Tauri
// =========================================================================
async fn persist_best_effort(
    refresh_token: String,
    device_id: Option<String>,
) -> (bool, Option<String>) {
    let result = tauri::async_runtime::spawn_blocking(move || {
        keyring_store(&refresh_token, device_id.as_deref())
    })
    .await;
    match result {
        Ok(Ok(())) => (true, None),
        Ok(Err(warning)) => (false, Some(warning)),
        Err(_) => (
            false,
            Some("Keyring OS non disponibile: sessione valida solo fino al riavvio.".to_string()),
        ),
    }
}

#[tauri::command]
pub async fn native_bootstrap(
    state: State<'_, AppState>,
    request: BootstrapRequest,
) -> Result<NativeBootstrapResult, NativeError> {
    let ctx = NativeContext::for_admin(state.http.clone())?;
    let outcome = perform_bootstrap(&ctx, &request).await?;
    let BootstrapOutcome {
        mut result,
        refresh_token,
        device_id,
    } = outcome;
    state
        .vault
        .set(Some(refresh_token.clone()), Some(device_id.clone()));
    let (persisted, warning) = persist_best_effort(refresh_token, Some(device_id)).await;
    result.refresh_persisted = persisted;
    result.warning = warning;
    Ok(result)
}

#[tauri::command]
pub async fn native_step_up(
    state: State<'_, AppState>,
    request: StepUpRequest,
) -> Result<NativeStepUpResult, NativeError> {
    let ctx = NativeContext::for_admin(state.http.clone())?;
    perform_step_up(&ctx, &request.access_token).await
}

#[tauri::command]
pub async fn native_refresh(
    state: State<'_, AppState>,
    app: tauri::AppHandle,
) -> Result<NativeRefreshResult, NativeError> {
    let _ = &app;
    let existing = state.vault.snapshot();
    let refresh_token = match existing.refresh_token.filter(|t| !t.is_empty()) {
        Some(token) => token,
        None => match tauri::async_runtime::spawn_blocking(keyring_load).await {
            Ok(Ok(Some(session))) => {
                state.vault.set(
                    Some(session.refresh_token.clone()),
                    session.device_id.clone(),
                );
                session.refresh_token
            }
            Ok(Ok(None)) => {
                return Err(NativeError::new(
                    "no_session",
                    "Nessuna sessione salvata: esegui bootstrap o pairing.",
                ));
            }
            Ok(Err(warning)) => {
                return Err(NativeError::new(
                    "keyring_unavailable",
                    format!("Impossibile leggere la sessione dal keyring: {warning}"),
                ));
            }
            Err(_) => {
                return Err(NativeError::new(
                    "keyring_unavailable",
                    "Lettura del keyring non riuscita.",
                ));
            }
        },
    };
    let ctx = NativeContext::for_operator(state.http.clone())?;
    match perform_refresh(&ctx, &refresh_token).await {
        Ok(outcome) => {
            let RefreshOutcome {
                mut result,
                refresh_token,
                device_id,
            } = outcome;
            let effective_device = device_id.clone().or(existing.device_id);
            if result.device_id.is_none() {
                result.device_id = effective_device.clone();
            }
            state
                .vault
                .set(Some(refresh_token.clone()), effective_device.clone());
            let (persisted, warning) = persist_best_effort(refresh_token, effective_device).await;
            result.refresh_persisted = persisted;
            result.warning = warning;
            Ok(result)
        }
        Err(err) => {
            // Refresh riusato/invalido o sessione revocata: azzera tutto.
            if err.status == Some(401) || err.status == Some(403) {
                state.vault.clear();
                let _ = tauri::async_runtime::spawn_blocking(keyring_clear).await;
            }
            Err(err)
        }
    }
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct KeyringSaveRequest {
    /// Refresh token (es. da pairing `claim` eseguito dal client JS).
    pub refresh_token: String,
    #[serde(default)]
    pub device_id: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct KeyringSaveResult {
    pub persisted: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub warning: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct KeyringLoadResult {
    /// True se una sessione salvata esiste; il refresh token non viene
    /// restituito alla WebView (resta nel guscio per `native_refresh`).
    pub has_session: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub device_id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub warning: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct KeyringClearResult {
    pub cleared: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub warning: Option<String>,
}

#[tauri::command]
pub async fn keyring_save_session(
    state: State<'_, AppState>,
    request: KeyringSaveRequest,
) -> Result<KeyringSaveResult, NativeError> {
    if !token_is_well_formed(&request.refresh_token, 512) {
        return Err(NativeError::new(
            "invalid_argument",
            "Refresh token non valido.",
        ));
    }
    if let Some(device_id) = request.device_id.as_deref() {
        if !device_id.is_empty() {
            validate_text_field(device_id, "device_id", 1, 80)?;
        }
    }
    state.vault.set(
        Some(request.refresh_token.clone()),
        request.device_id.clone(),
    );
    let (persisted, warning) = persist_best_effort(request.refresh_token, request.device_id).await;
    Ok(KeyringSaveResult { persisted, warning })
}

#[tauri::command]
pub async fn keyring_load_session(
    state: State<'_, AppState>,
) -> Result<KeyringLoadResult, NativeError> {
    match tauri::async_runtime::spawn_blocking(keyring_load).await {
        Ok(Ok(Some(session))) => {
            let device_id = session.device_id.clone();
            state
                .vault
                .set(Some(session.refresh_token), device_id.clone());
            Ok(KeyringLoadResult {
                has_session: true,
                device_id,
                warning: None,
            })
        }
        Ok(Ok(None)) => Ok(KeyringLoadResult {
            has_session: false,
            device_id: None,
            warning: None,
        }),
        Ok(Err(warning)) => Ok(KeyringLoadResult {
            has_session: false,
            device_id: None,
            warning: Some(warning),
        }),
        Err(_) => Ok(KeyringLoadResult {
            has_session: false,
            device_id: None,
            warning: Some("Lettura del keyring non riuscita.".to_string()),
        }),
    }
}

#[tauri::command]
pub async fn keyring_clear_session(
    state: State<'_, AppState>,
) -> Result<KeyringClearResult, NativeError> {
    state.vault.clear();
    let warning = match tauri::async_runtime::spawn_blocking(keyring_clear).await {
        Ok(Ok(())) => None,
        Ok(Err(warning)) => Some(warning),
        Err(_) => Some("Rimozione dal keyring non riuscita.".to_string()),
    };
    Ok(KeyringClearResult {
        cleared: true,
        warning,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use std::net::TcpListener;
    use std::sync::atomic::{AtomicU64, Ordering};
    use std::sync::{Arc, Mutex};

    static TEST_COUNTER: AtomicU64 = AtomicU64::new(0);

    #[derive(Debug, Clone)]
    struct RecordedRequest {
        head: String,
        body: String,
    }

    struct FakeServer {
        base_url: String,
        requests: Arc<Mutex<Vec<RecordedRequest>>>,
    }

    fn find_subslice(haystack: &[u8], needle: &[u8]) -> Option<usize> {
        haystack.windows(needle.len()).position(|w| w == needle)
    }

    fn read_http_request(stream: &mut std::net::TcpStream) -> RecordedRequest {
        use std::io::Read;
        stream
            .set_read_timeout(Some(Duration::from_secs(5)))
            .expect("read timeout");
        let mut buf: Vec<u8> = Vec::new();
        let mut chunk = [0u8; 4096];
        let header_end = loop {
            let n = stream.read(&mut chunk).expect("read headers");
            if n == 0 {
                break buf.len();
            }
            buf.extend_from_slice(&chunk[..n]);
            if let Some(pos) = find_subslice(&buf, b"\r\n\r\n") {
                break pos + 4;
            }
        };
        let head = String::from_utf8_lossy(&buf[..header_end]).to_string();
        let content_length = head
            .lines()
            .find_map(|line| {
                let (name, value) = line.split_once(':')?;
                if name.eq_ignore_ascii_case("content-length") {
                    value.trim().parse::<usize>().ok()
                } else {
                    None
                }
            })
            .unwrap_or(0);
        while buf.len() < header_end + content_length {
            let n = stream.read(&mut chunk).expect("read body");
            if n == 0 {
                break;
            }
            buf.extend_from_slice(&chunk[..n]);
        }
        let end = (header_end + content_length).min(buf.len());
        RecordedRequest {
            head,
            body: String::from_utf8_lossy(&buf[header_end..end]).to_string(),
        }
    }

    fn start_fake_server(responses: Vec<(u16, String)>) -> FakeServer {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind fake server");
        let port = listener.local_addr().expect("local addr").port();
        let requests: Arc<Mutex<Vec<RecordedRequest>>> = Arc::new(Mutex::new(Vec::new()));
        let recorded = requests.clone();
        std::thread::spawn(move || {
            for (status, body) in responses {
                let Ok((mut stream, _)) = listener.accept() else {
                    return;
                };
                let request = read_http_request(&mut stream);
                recorded.lock().expect("lock recorded").push(request);
                let reason = if status == 200 { "OK" } else { "Error" };
                let response = format!(
                    "HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
                let _ = stream.write_all(response.as_bytes());
                let _ = stream.flush();
            }
        });
        FakeServer {
            base_url: format!("http://127.0.0.1:{port}/api/v1"),
            requests,
        }
    }

    fn temp_runtime_dir(tag: &str) -> PathBuf {
        let id = TEST_COUNTER.fetch_add(1, Ordering::SeqCst);
        let dir = std::env::temp_dir().join(format!(
            "myagent-tauri-test-{tag}-{}-{id}",
            std::process::id()
        ));
        std::fs::create_dir_all(dir.join("myagentd")).expect("create temp runtime dir");
        dir
    }

    #[cfg(unix)]
    fn write_secret_file(runtime_dir: &Path, name: &str, content: &str, mode: u32) {
        use std::os::unix::fs::OpenOptionsExt;
        let path = runtime_dir.join("myagentd").join(name);
        let mut file = std::fs::OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(mode)
            .open(&path)
            .expect("open secret file");
        use std::io::Write as _;
        file.write_all(content.as_bytes()).expect("write secret");
    }

    fn test_client() -> reqwest::Client {
        reqwest::Client::builder()
            .timeout(Duration::from_secs(5))
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .expect("test http client")
    }

    fn ctx(
        runtime_dir: PathBuf,
        admin_base_url: String,
        operator_base_url: String,
    ) -> NativeContext {
        NativeContext {
            http: test_client(),
            admin_base_url,
            operator_base_url,
            runtime_dir,
        }
    }

    #[tokio::test]
    async fn bootstrap_keeps_refresh_token_out_of_webview_result() {
        let dir = temp_runtime_dir("bootstrap");
        write_secret_file(
            &dir,
            "bootstrap.json",
            r#"{"secret":"bts_supersecret","created_at":"2026-12-22T00:00:00Z","expires_at":"2099-01-01T00:00:00Z"}"#,
            0o600,
        );
        let server = start_fake_server(vec![(
            200,
            r#"{"device_id":"dev_1","access_token":"at_access_1","refresh_token":"rt_refresh_supersecret","token_type":"Bearer","expires_in":900,"server_version":"0.1.0"}"#.to_string(),
        )]);
        let ctx = ctx(
            dir.clone(),
            server.base_url.clone(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        let request = BootstrapRequest {
            device: Some(DeviceRegistration {
                name: Some("desktop-test".into()),
                platform: Some("linux".into()),
                app_version: Some("0.1.0".into()),
            }),
        };
        let outcome = perform_bootstrap(&ctx, &request)
            .await
            .expect("bootstrap ok");
        assert_eq!(outcome.refresh_token, "rt_refresh_supersecret");
        assert_eq!(outcome.result.access_token, "at_access_1");
        assert_eq!(outcome.result.device_id, "dev_1");
        // Il risultato serializzato non contiene né segreto né refresh token.
        let serialized = serde_json::to_string(&outcome.result).expect("serialize result");
        assert!(!serialized.contains("rt_refresh_supersecret"));
        assert!(!serialized.contains("bts_supersecret"));
        assert!(serialized.contains("\"access_token\""));
        // Richiesta: path admin corretto, segreto nel body, nessun header Authorization.
        let requests = server.requests.lock().expect("lock");
        assert_eq!(requests.len(), 1);
        assert!(
            requests[0]
                .head
                .starts_with("POST /api/v1/auth/bootstrap HTTP/1.1"),
            "{}",
            requests[0].head
        );
        assert!(requests[0].body.contains("bts_supersecret"));
        assert!(requests[0].body.contains("\"platform\":\"linux\""));
        assert!(!requests[0]
            .head
            .to_ascii_lowercase()
            .contains("authorization:"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn bootstrap_rejects_world_readable_secret_file_without_http() {
        let dir = temp_runtime_dir("insecure");
        write_secret_file(&dir, "bootstrap.json", r#"{"secret":"bts_x"}"#, 0o644);
        let ctx = ctx(
            dir.clone(),
            "http://127.0.0.1:1/api/v1".into(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        let err = perform_bootstrap(&ctx, &BootstrapRequest::default())
            .await
            .expect_err("must reject insecure file");
        assert_eq!(err.code, "bootstrap_file_insecure");
        assert!(err.message.contains("0644"));
        assert!(!err.message.contains("bts_x"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn bootstrap_rejects_missing_file() {
        let dir = temp_runtime_dir("missing");
        let ctx = ctx(
            dir.clone(),
            "http://127.0.0.1:1/api/v1".into(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        let err = perform_bootstrap(&ctx, &BootstrapRequest::default())
            .await
            .expect_err("must reject missing file");
        assert_eq!(err.code, "bootstrap_file_missing");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[cfg(unix)]
    #[tokio::test]
    async fn secret_file_symlink_is_rejected() {
        let dir = temp_runtime_dir("symlink");
        let target = dir.join("real-secret.json");
        std::fs::write(&target, r#"{"secret":"bts_target"}"#).expect("write target");
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&target, std::fs::Permissions::from_mode(0o600))
            .expect("chmod target");
        std::os::unix::fs::symlink(&target, dir.join("myagentd").join("bootstrap.json"))
            .expect("symlink");
        let ctx = ctx(
            dir.clone(),
            "http://127.0.0.1:1/api/v1".into(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        let err = perform_bootstrap(&ctx, &BootstrapRequest::default())
            .await
            .expect_err("must reject symlink");
        assert_eq!(err.code, "bootstrap_file_insecure");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn step_up_sends_bearer_and_returns_only_result() {
        let dir = temp_runtime_dir("stepup");
        write_secret_file(
            &dir,
            "admin-token.json",
            r#"{"token":"rts_onetime_supersecret","created_at":"2026-12-22T00:00:00Z","expires_at":"2099-01-01T00:00:00Z"}"#,
            0o600,
        );
        let server = start_fake_server(vec![(
            200,
            r#"{"reauthenticated":true,"authenticated_at":"2026-12-22T10:00:00Z","admin_recent_until":"2026-12-22T10:15:00Z"}"#.to_string(),
        )]);
        let ctx = ctx(
            dir.clone(),
            server.base_url.clone(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        let result = perform_step_up(&ctx, "at_current_admin_access")
            .await
            .expect("step-up ok");
        let serialized = serde_json::to_string(&result).expect("serialize step-up");
        assert!(!serialized.contains("rts_onetime_supersecret"));
        let value: serde_json::Value = serde_json::from_str(&serialized).expect("json");
        let mut keys: Vec<&str> = value
            .as_object()
            .expect("object")
            .keys()
            .map(String::as_str)
            .collect();
        keys.sort_unstable();
        assert_eq!(
            keys,
            vec!["admin_recent_until", "authenticated_at", "reauthenticated"]
        );
        let requests = server.requests.lock().expect("lock");
        assert_eq!(requests.len(), 1);
        assert!(
            requests[0]
                .head
                .starts_with("POST /api/v1/auth/step-up HTTP/1.1"),
            "{}",
            requests[0].head
        );
        assert!(requests[0]
            .head
            .to_ascii_lowercase()
            .contains("authorization: bearer at_current_admin_access"));
        assert!(requests[0].body.contains("rts_onetime_supersecret"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn step_up_maps_backend_403_without_leaking_token() {
        let dir = temp_runtime_dir("stepup403");
        write_secret_file(
            &dir,
            "admin-token.json",
            r#"{"token":"rts_expired_supersecret"}"#,
            0o600,
        );
        let server = start_fake_server(vec![(
            403,
            r#"{"code":"reauth_token_invalid","detail":"Token di ri-autenticazione non valido, scaduto o già utilizzato."}"#.to_string(),
        )]);
        let ctx = ctx(
            dir.clone(),
            server.base_url.clone(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        let err = perform_step_up(&ctx, "at_current_admin_access")
            .await
            .expect_err("step-up 403");
        assert_eq!(err.code, "backend_error");
        assert_eq!(err.backend_code.as_deref(), Some("reauth_token_invalid"));
        assert_eq!(err.status, Some(403));
        assert!(!err.message.contains("rts_expired_supersecret"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn step_up_requires_well_formed_access_token() {
        let dir = temp_runtime_dir("stepupbad");
        write_secret_file(&dir, "admin-token.json", r#"{"token":"rts_ok"}"#, 0o600);
        let ctx = ctx(
            dir.clone(),
            "http://127.0.0.1:1/api/v1".into(),
            "http://127.0.0.1:1/api/v1".into(),
        );
        for bad in ["", "   ", "at token with spaces", "at\nnewline"] {
            let err = perform_step_up(&ctx, bad)
                .await
                .expect_err("must reject access token");
            assert_eq!(err.code, "invalid_argument");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn refresh_rotates_and_returns_only_access_token() {
        let dir = temp_runtime_dir("refresh");
        let server = start_fake_server(vec![(
            200,
            r#"{"device_id":"dev_9","access_token":"at_new","refresh_token":"rt_new_supersecret","token_type":"Bearer","expires_in":900,"server_version":"0.1.0"}"#.to_string(),
        )]);
        let ctx = ctx(dir.clone(), String::new(), server.base_url.clone());
        let outcome = perform_refresh(&ctx, "rt_old").await.expect("refresh ok");
        assert_eq!(outcome.refresh_token, "rt_new_supersecret");
        let serialized = serde_json::to_string(&outcome.result).expect("serialize");
        assert!(serialized.contains("at_new"));
        assert!(!serialized.contains("rt_new_supersecret"));
        assert!(!serialized.contains("rt_old"));
        let requests = server.requests.lock().expect("lock");
        assert!(requests[0]
            .head
            .starts_with("POST /api/v1/auth/refresh HTTP/1.1"));
        assert!(requests[0].body.contains("rt_old"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// Round-trip reale sul Secret Service. Ignorato di default: richiede una
    /// sessione D-Bus con un keyring sbloccato (in CI/container si esegue con
    /// `cargo test -- --ignored keyring_store_load_clear_roundtrip`).
    #[test]
    #[ignore = "richiede un Secret Service sbloccato"]
    fn keyring_store_load_clear_roundtrip() {
        if let Err(reason) = keyring_store("rt_keyring_test_token", Some("dev_keyring_test")) {
            assert!(
                !reason.contains("rt_keyring_test_token"),
                "il messaggio non deve contenere segreti"
            );
            eprintln!("Secret Service non disponibile, test saltato: {reason}");
            return;
        }
        let loaded = keyring_load()
            .expect("lettura keyring")
            .expect("sessione salvata");
        assert_eq!(loaded.refresh_token, "rt_keyring_test_token");
        assert_eq!(loaded.device_id.as_deref(), Some("dev_keyring_test"));
        keyring_clear().expect("pulizia keyring");
        assert!(keyring_load().expect("lettura dopo clear").is_none());
    }

    #[test]
    fn token_validation_rejects_whitespace_and_controls() {
        assert!(token_is_well_formed("at_abc-123_XYZ", 512));
        assert!(!token_is_well_formed("", 512));
        assert!(!token_is_well_formed("with space", 512));
        assert!(!token_is_well_formed("with\nnewline", 512));
        assert!(!token_is_well_formed(&"a".repeat(513), 512));
    }

    #[test]
    fn device_validation_rejects_bad_text() {
        assert!(validate_text_field("desktop-locale", "device.name", 1, 100).is_ok());
        assert!(validate_text_field("", "device.name", 1, 100).is_err());
        assert!(validate_text_field("   ", "device.name", 1, 100).is_err());
        assert!(validate_text_field("bad\nname", "device.name", 1, 100).is_err());
        assert!(validate_text_field(&"x".repeat(101), "device.name", 1, 100).is_err());
    }
}
