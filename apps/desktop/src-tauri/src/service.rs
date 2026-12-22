//! Adapter ristretto verso `systemd --user` per il servizio `myagentd.service`.
//!
//! Non esiste una shell generica: l'unico eseguibile invocato è `systemctl`
//! con argomenti fissi `--user start|stop|restart|is-active myagentd.service`
//! (allowlist in [`ServiceAction`]). Lo stato del backend viene letto anche
//! dall'endpoint loopback `/health` dell'operatore (senza auth).

use crate::config;
use crate::error::NativeError;
use crate::state::AppState;
use serde::{Deserialize, Serialize};
use std::net::{TcpStream, ToSocketAddrs};
use std::process::Command;
use std::time::Duration;
use tauri::State;

/// Nome dell'unità `systemd --user` (ADR-0023).
pub const SERVICE_UNIT: &str = "myagentd.service";
/// Eseguibile invocato dall'adapter (mai una shell).
pub const SYSTEMCTL: &str = "systemctl";

/// Azioni consentite dal guscio verso systemd (allowlist chiusa).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ServiceAction {
    Start,
    Stop,
    Restart,
}

impl ServiceAction {
    /// Parse rigido: qualunque altra stringa viene rifiutata.
    pub fn parse(raw: &str) -> Option<Self> {
        match raw {
            "start" => Some(Self::Start),
            "stop" => Some(Self::Stop),
            "restart" => Some(Self::Restart),
            _ => None,
        }
    }

    pub fn systemctl_arg(self) -> &'static str {
        match self {
            Self::Start => "start",
            Self::Stop => "stop",
            Self::Restart => "restart",
        }
    }
}

/// Argomenti esatti passati a `systemctl` (nessuna interpolazione utente).
pub fn systemctl_args(action: ServiceAction) -> [&'static str; 3] {
    ["--user", action.systemctl_arg(), SERVICE_UNIT]
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ServiceState {
    Active,
    Activating,
    Deactivating,
    Inactive,
    Failed,
    Unknown,
}

impl ServiceState {
    /// Etichetta breve per il menu del tray.
    pub fn tray_label(self) -> &'static str {
        match self {
            Self::Active => "Servizio: attivo",
            Self::Activating => "Servizio: avvio in corso",
            Self::Deactivating => "Servizio: arresto in corso",
            Self::Inactive => "Servizio: non attivo",
            Self::Failed => "Servizio: errore",
            Self::Unknown => "Servizio: sconosciuto",
        }
    }
}

/// Esito della lettura dello stato systemd.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ServiceQuery {
    pub state: ServiceState,
    pub available: bool,
    pub detail: Option<String>,
}

/// Stato completo esposto al tray e al comando `service_status`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ServiceStatus {
    /// Stato effettivo: `active` se systemd è attivo oppure il backend risponde.
    pub state: ServiceState,
    pub active: bool,
    /// True se `systemctl --user` è utilizzabile in questa sessione.
    pub available: bool,
    /// True se `GET {operator}/health` risponde `ok`.
    pub backend_reachable: bool,
    pub unit: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub detail: Option<String>,
}

impl ServiceStatus {
    pub fn tray_label(&self) -> &'static str {
        self.state.tray_label()
    }
}

/// Interpreta l'output di `systemctl --user is-active myagentd.service`.
pub fn parse_active_state(output: &str) -> ServiceState {
    match output.lines().map(str::trim).find(|l| !l.is_empty()) {
        Some("active") => ServiceState::Active,
        Some("activating") | Some("reloading") => ServiceState::Activating,
        Some("deactivating") => ServiceState::Deactivating,
        Some("inactive") => ServiceState::Inactive,
        Some("failed") => ServiceState::Failed,
        _ => ServiceState::Unknown,
    }
}

fn truncate_detail(text: &str) -> Option<String> {
    let cleaned = text.trim();
    if cleaned.is_empty() {
        return None;
    }
    let out: String = cleaned.chars().take(200).collect();
    Some(out)
}

/// Esegue `systemctl --user is-active myagentd.service` (senza shell).
pub fn query_systemd_state() -> ServiceQuery {
    match Command::new(SYSTEMCTL)
        .args(["--user", "is-active", SERVICE_UNIT])
        .output()
    {
        Ok(output) => {
            let stdout = String::from_utf8_lossy(&output.stdout);
            let state = parse_active_state(&stdout);
            if state == ServiceState::Unknown && !output.status.success() {
                // Es. "Failed to connect to bus": systemd utente non raggiungibile.
                let stderr = truncate_detail(&String::from_utf8_lossy(&output.stderr));
                return ServiceQuery {
                    state: ServiceState::Unknown,
                    available: false,
                    detail: stderr,
                };
            }
            ServiceQuery {
                state,
                available: true,
                detail: None,
            }
        }
        Err(err) => ServiceQuery {
            state: ServiceState::Unknown,
            available: false,
            detail: Some(format!("systemctl non disponibile: {err}")),
        },
    }
}

/// Esegue un'azione allowlistata e poi rilegge lo stato.
pub fn run_service_action(action: ServiceAction) -> Result<ServiceQuery, NativeError> {
    let output = Command::new(SYSTEMCTL)
        .args(systemctl_args(action))
        .output()
        .map_err(|err| {
            NativeError::new(
                "service_unavailable",
                format!("systemctl --user non disponibile in questa sessione: {err}"),
            )
        })?;
    if !output.status.success() {
        let stderr = truncate_detail(&String::from_utf8_lossy(&output.stderr))
            .unwrap_or_else(|| format!("systemctl è uscito con stato {}", output.status));
        return Err(NativeError {
            code: "service_action_failed".to_string(),
            message: format!(
                "Azione '{}' su {} non riuscita: {stderr}",
                action.systemctl_arg(),
                SERVICE_UNIT
            ),
            backend_code: None,
            status: None,
        });
    }
    Ok(query_systemd_state())
}

/// Combinazione stato systemd + raggiungibilità del backend.
pub fn build_status(sys: ServiceQuery, backend_reachable: bool) -> ServiceStatus {
    let active = sys.state == ServiceState::Active || backend_reachable;
    let state = if active {
        ServiceState::Active
    } else {
        sys.state
    };
    ServiceStatus {
        state,
        active,
        available: sys.available,
        backend_reachable,
        unit: SERVICE_UNIT,
        detail: sys.detail,
    }
}

/// Probe TCP breve sull'URL operatore (per il tray, senza HTTP completo).
pub fn probe_operator_tcp(operator_base_url: &str) -> bool {
    let Ok(url) = url::Url::parse(operator_base_url) else {
        return false;
    };
    let Some(host) = url.host_str() else {
        return false;
    };
    let port = url.port_or_known_default().unwrap_or(80);
    let Ok(addrs) = (host, port).to_socket_addrs() else {
        return false;
    };
    for addr in addrs.take(4) {
        if TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok() {
            return true;
        }
    }
    false
}

/// `GET {operator}/health` (senza auth): `true` solo se risponde `{"status":"ok"}`.
pub async fn health_reachable(http: &reqwest::Client, operator_base_url: &str) -> bool {
    let url = format!("{}/health", operator_base_url.trim_end_matches('/'));
    let response = match http.get(url).timeout(Duration::from_secs(2)).send().await {
        Ok(response) => response,
        Err(_) => return false,
    };
    if !response.status().is_success() {
        return false;
    }
    match response.json::<serde_json::Value>().await {
        Ok(value) => value.get("status").and_then(|s| s.as_str()) == Some("ok"),
        Err(_) => false,
    }
}

/// Stato corrente (systemd + health loopback) per il tray.
pub fn status_snapshot() -> ServiceStatus {
    let sys = query_systemd_state();
    let reachable = probe_operator_tcp(&config::operator_base_url_or_default());
    build_status(sys, reachable)
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ServiceActionRequest {
    /// `start` | `stop` | `restart` (allowlist).
    pub action: String,
    /// Obbligatorio a `true` per `stop` (ADR-0023: l'arresto richiede conferma).
    #[serde(default)]
    pub confirm: Option<bool>,
}

#[tauri::command]
pub async fn service_status(state: State<'_, AppState>) -> Result<ServiceStatus, NativeError> {
    let sys = tauri::async_runtime::spawn_blocking(query_systemd_state)
        .await
        .map_err(|_| {
            NativeError::new("service_status_failed", "Lettura dello stato non riuscita.")
        })?;
    let base = config::operator_base_url()?;
    let reachable = health_reachable(&state.http, &base).await;
    Ok(build_status(sys, reachable))
}

#[tauri::command]
pub async fn service_action(
    app: tauri::AppHandle,
    state: State<'_, AppState>,
    request: ServiceActionRequest,
) -> Result<ServiceStatus, NativeError> {
    let action = ServiceAction::parse(&request.action).ok_or_else(|| {
        NativeError::new(
            "service_action_denied",
            "Azione non consentita: sono ammesse solo start, stop e restart di myagentd.service.",
        )
    })?;
    if action == ServiceAction::Stop && request.confirm != Some(true) {
        return Err(NativeError::new(
            "confirmation_required",
            "L'arresto del servizio richiede conferma esplicita (confirm: true).",
        ));
    }
    let sys = tauri::async_runtime::spawn_blocking(move || run_service_action(action))
        .await
        .map_err(|_| {
            NativeError::new("service_action_failed", "Azione sul servizio non riuscita.")
        })??;
    let base = config::operator_base_url()?;
    let backend_reachable = health_reachable(&state.http, &base).await;
    let status = build_status(sys, backend_reachable);
    crate::tray::publish_status(&app, &status);
    Ok(status)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn allowlist_accepts_only_start_stop_restart() {
        assert_eq!(ServiceAction::parse("start"), Some(ServiceAction::Start));
        assert_eq!(ServiceAction::parse("stop"), Some(ServiceAction::Stop));
        assert_eq!(
            ServiceAction::parse("restart"),
            Some(ServiceAction::Restart)
        );
    }

    #[test]
    fn allowlist_rejects_everything_else() {
        for raw in [
            "",
            "status",
            "enable",
            "disable",
            "daemon-reload",
            "start; rm -rf /",
            "start\n--now",
            "kill",
            "poweroff",
            "STOP",
            " stop",
            "stop ",
            "--user",
        ] {
            assert!(
                ServiceAction::parse(raw).is_none(),
                "dovrebbe rifiutare {raw:?}"
            );
        }
    }

    #[test]
    fn systemctl_args_are_fixed() {
        assert_eq!(
            systemctl_args(ServiceAction::Start),
            ["--user", "start", "myagentd.service"]
        );
        assert_eq!(
            systemctl_args(ServiceAction::Stop),
            ["--user", "stop", "myagentd.service"]
        );
        assert_eq!(
            systemctl_args(ServiceAction::Restart),
            ["--user", "restart", "myagentd.service"]
        );
    }

    #[test]
    fn is_active_output_is_parsed_strictly() {
        assert_eq!(parse_active_state("active\n"), ServiceState::Active);
        assert_eq!(parse_active_state("inactive\n"), ServiceState::Inactive);
        assert_eq!(parse_active_state("failed\n"), ServiceState::Failed);
        assert_eq!(parse_active_state("activating\n"), ServiceState::Activating);
        assert_eq!(
            parse_active_state("deactivating\n"),
            ServiceState::Deactivating
        );
        assert_eq!(parse_active_state(""), ServiceState::Unknown);
        assert_eq!(parse_active_state("weird"), ServiceState::Unknown);
    }

    #[test]
    fn health_probe_wins_over_inactive_systemd() {
        let sys = ServiceQuery {
            state: ServiceState::Inactive,
            available: true,
            detail: None,
        };
        let status = build_status(sys, true);
        assert!(status.active);
        assert_eq!(status.state, ServiceState::Active);

        let sys = ServiceQuery {
            state: ServiceState::Failed,
            available: true,
            detail: None,
        };
        let status = build_status(sys, false);
        assert!(!status.active);
        assert_eq!(status.state, ServiceState::Failed);
    }

    #[test]
    fn tray_labels_are_stable() {
        assert_eq!(ServiceState::Active.tray_label(), "Servizio: attivo");
        assert_eq!(ServiceState::Inactive.tray_label(), "Servizio: non attivo");
        assert_eq!(ServiceState::Unknown.tray_label(), "Servizio: sconosciuto");
    }
}
