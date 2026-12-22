//! Errori strutturati restituiti al JS dai comandi nativi del guscio.
//!
//! Tauri serializza l'errore di un comando con `Serialize`: il payload arriva
//! alla WebView come `{ code, message, backend_code?, status? }`. I messaggi
//! non contengono mai segreti (bootstrap secret, token di sessione, token di
//! step-up): sono solo codici stabili e testi per l'utente.

use serde::Serialize;
use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NativeError {
    /// Codice stabile per la UI (es. `bootstrap_file_missing`).
    pub code: String,
    /// Messaggio per l'utente, già redatto (niente segreti).
    pub message: String,
    /// Codice `Problem Details` restituito da myagentd, se presente.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub backend_code: Option<String>,
    /// HTTP status del listener, se la chiamata è arrivata al backend.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub status: Option<u16>,
}

impl NativeError {
    pub fn new(code: &str, message: impl Into<String>) -> Self {
        Self {
            code: code.to_string(),
            message: message.into(),
            backend_code: None,
            status: None,
        }
    }

    pub fn backend(
        code: &str,
        message: impl Into<String>,
        backend_code: Option<String>,
        status: Option<u16>,
    ) -> Self {
        Self {
            code: code.to_string(),
            message: message.into(),
            backend_code,
            status,
        }
    }
}

impl fmt::Display for NativeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.code, self.message)
    }
}

impl std::error::Error for NativeError {}
