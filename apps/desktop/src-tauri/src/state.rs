//! Stato condiviso del guscio: client HTTP verso i listener e vault in memoria
//! della sessione (refresh token). Il refresh token non viene mai restituito
//! alla WebView: vive qui (e nel keyring OS), ADR-0022/ADR-0024.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

/// Vault in memoria: solo il refresh token e l'id dispositivo.
#[derive(Debug, Default)]
pub struct SessionVault {
    inner: Mutex<VaultInner>,
}

#[derive(Debug, Default)]
struct VaultInner {
    refresh_token: Option<String>,
    device_id: Option<String>,
}

/// Copia della sessione per uso interno (mai serializzata verso la WebView).
pub struct VaultSnapshot {
    pub refresh_token: Option<String>,
    pub device_id: Option<String>,
}

impl SessionVault {
    /// Sostituisce il refresh token/device id in memoria.
    pub fn set(&self, refresh_token: Option<String>, device_id: Option<String>) {
        let mut guard = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        guard.refresh_token = refresh_token;
        guard.device_id = device_id;
    }

    pub fn snapshot(&self) -> VaultSnapshot {
        let guard = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        VaultSnapshot {
            refresh_token: guard.refresh_token.clone(),
            device_id: guard.device_id.clone(),
        }
    }

    pub fn clear(&self) {
        let mut guard = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        guard.refresh_token = None;
        guard.device_id = None;
    }
}

/// Stato gestito da Tauri per i comandi nativi.
pub struct AppState {
    pub http: reqwest::Client,
    pub vault: SessionVault,
}

impl AppState {
    pub fn new() -> Result<Self, crate::error::NativeError> {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(10))
            .connect_timeout(Duration::from_secs(2))
            // Nessun redirect: i segreti vanno solo al listener configurato.
            .redirect(reqwest::redirect::Policy::none())
            .user_agent(format!("myagent-desktop/{}", env!("CARGO_PKG_VERSION")))
            .build()
            .map_err(|e| {
                crate::error::NativeError::new(
                    "http_client_init_failed",
                    format!("Client HTTP non inizializzabile: {e}"),
                )
            })?;
        Ok(Self {
            http,
            vault: SessionVault::default(),
        })
    }
}

/// Flag impostato quando l'utente sceglie "Esci" dal tray: solo allora la
/// chiusura della finestra termina il processo. La chiusura normale nasconde
/// la finestra nel tray e non ferma il servizio (ADR-0023/ADR-0024).
pub struct QuitRequested(Arc<AtomicBool>);

impl QuitRequested {
    pub fn new() -> Self {
        Self(Arc::new(AtomicBool::new(false)))
    }

    pub fn mark(&self) {
        self.0.store(true, Ordering::SeqCst);
    }

    pub fn is_set(&self) -> bool {
        self.0.load(Ordering::SeqCst)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn vault_keeps_and_clears_refresh_token() {
        let vault = SessionVault::default();
        assert!(vault.snapshot().refresh_token.is_none());
        vault.set(Some("rt_1".into()), Some("dev_1".into()));
        let snap = vault.snapshot();
        assert_eq!(snap.refresh_token.as_deref(), Some("rt_1"));
        assert_eq!(snap.device_id.as_deref(), Some("dev_1"));
        vault.clear();
        assert!(vault.snapshot().refresh_token.is_none());
        assert!(vault.snapshot().device_id.is_none());
    }

    #[test]
    fn quit_flag_is_one_way() {
        let flag = QuitRequested::new();
        assert!(!flag.is_set());
        flag.mark();
        assert!(flag.is_set());
    }
}
