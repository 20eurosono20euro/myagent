//! Notifiche native e autostart (plugin Tauri 2, ADR-0024).
//!
//! Le API dei plugin non sono concesse direttamente alla WebView: il JS chiama
//! solo i comandi allowlistati qui sotto, con payload validati. Le notifiche
//! servono per approvazioni e completamenti (kind allowlistati).

use crate::error::NativeError;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};
use tauri_plugin_autostart::ManagerExt;
use tauri_plugin_notification::NotificationExt;

/// Categorie ammesse per una notifica.
pub const NOTIFY_KINDS: [&str; 4] = ["approval", "completion", "info", "error"];
const MAX_TITLE_CHARS: usize = 120;
const MAX_BODY_CHARS: usize = 1000;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct NotifyRequest {
    /// `approval` | `completion` | `info` | `error`.
    pub kind: String,
    pub title: String,
    pub body: String,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct NotifyResult {
    pub delivered: bool,
    pub kind: String,
}

/// Validazione pura del payload notifica (testabile senza Tauri).
pub fn validate_notification(
    kind: &str,
    title: &str,
    body: &str,
) -> Result<(String, String), NativeError> {
    if !NOTIFY_KINDS.contains(&kind) {
        return Err(NativeError::new(
            "invalid_argument",
            "Tipo di notifica non valido: usa approval, completion, info o error.",
        ));
    }
    let title = title.trim();
    let body = body.trim();
    let title_chars = title.chars().count();
    if title_chars == 0 || title_chars > MAX_TITLE_CHARS || title.chars().any(char::is_control) {
        return Err(NativeError::new(
            "invalid_argument",
            format!("Titolo notifica non valido (1-{MAX_TITLE_CHARS} caratteri, senza controlli)."),
        ));
    }
    let body_chars = body.chars().count();
    let bad_body = body
        .chars()
        .any(|c| c.is_control() && c != '\n' && c != '\t');
    if body_chars == 0 || body_chars > MAX_BODY_CHARS || bad_body {
        return Err(NativeError::new(
            "invalid_argument",
            format!("Testo notifica non valido (1-{MAX_BODY_CHARS} caratteri)."),
        ));
    }
    Ok((title.to_string(), body.to_string()))
}

/// Invia una notifica di sistema (approvazione/completamento/info/errore).
#[tauri::command]
pub fn native_notify(app: AppHandle, request: NotifyRequest) -> Result<NotifyResult, NativeError> {
    let (title, body) = validate_notification(&request.kind, &request.title, &request.body)?;
    app.notification()
        .builder()
        .title(title)
        .body(body)
        .show()
        .map_err(|err| {
            let text = format!("Notifica non recapitata dal sistema: {err}");
            NativeError::new(
                "notification_failed",
                text.chars().take(300).collect::<String>(),
            )
        })?;
    let _ = app.emit(
        crate::tray::EVENT_NOTIFICATION,
        serde_json::json!({ "kind": request.kind, "delivered": true }),
    );
    Ok(NotifyResult {
        delivered: true,
        kind: request.kind,
    })
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct AutostartResult {
    pub enabled: bool,
}

/// Legge lo stato dell'autostart (XDG autostart su Linux).
#[tauri::command]
pub fn autostart_get(app: AppHandle) -> Result<bool, NativeError> {
    app.autolaunch().is_enabled().map_err(|err| {
        NativeError::new(
            "autostart_unavailable",
            format!("Stato autostart non leggibile: {err}"),
        )
    })
}

/// Abilita/disabilita l'avvio automatico al login (flag `--hidden`).
#[tauri::command]
pub fn autostart_set(app: AppHandle, enabled: bool) -> Result<AutostartResult, NativeError> {
    let manager = app.autolaunch();
    let outcome = if enabled {
        manager.enable()
    } else {
        manager.disable()
    };
    outcome.map_err(|err| {
        NativeError::new(
            "autostart_failed",
            format!(
                "Impossibile {} l'avvio automatico: {err}",
                if enabled { "abilitare" } else { "disabilitare" }
            ),
        )
    })?;
    let current = manager.is_enabled().map_err(|err| {
        NativeError::new(
            "autostart_unavailable",
            format!("Stato autostart non leggibile: {err}"),
        )
    })?;
    Ok(AutostartResult { enabled: current })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn notification_accepts_allowlisted_kinds() {
        for kind in NOTIFY_KINDS {
            let ok =
                validate_notification(kind, "Approvazione richiesta", "Un tool attende conferma.");
            assert!(ok.is_ok(), "kind {kind} dovrebbe essere ammesso");
        }
    }

    #[test]
    fn notification_rejects_unknown_kind_and_bad_payload() {
        assert_eq!(
            validate_notification("rm-rf", "t", "b").unwrap_err().code,
            "invalid_argument"
        );
        assert_eq!(
            validate_notification("info", "", "b").unwrap_err().code,
            "invalid_argument"
        );
        assert_eq!(
            validate_notification("info", "t", "").unwrap_err().code,
            "invalid_argument"
        );
        assert_eq!(
            validate_notification("info", &"x".repeat(121), "b")
                .unwrap_err()
                .code,
            "invalid_argument"
        );
        assert_eq!(
            validate_notification("info", "t", &"x".repeat(1001))
                .unwrap_err()
                .code,
            "invalid_argument"
        );
        assert_eq!(
            validate_notification("info", "bad\ntitle", "b")
                .unwrap_err()
                .code,
            "invalid_argument"
        );
        assert!(validate_notification("approval", "t", "riga 1\nriga 2").is_ok());
    }
}
