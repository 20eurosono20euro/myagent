//! Configurazione non segreta del guscio: base URL dei due listener e runtime
//! dir dell'utente (ADR-0022 §1, ADR-0012).
//!
//! L'admin listener resta **solo loopback**: un override non loopback viene
//! rifiutato prima di qualunque chiamata. L'operatore può essere sovrascritto
//! (es. proxy tailnet locale) con `MYAGENT_DESKTOP_OPERATOR_URL`.

use crate::error::NativeError;
use std::path::{Path, PathBuf};

pub const DEFAULT_OPERATOR_BASE_URL: &str = "http://127.0.0.1:8765/api/v1";
pub const DEFAULT_ADMIN_BASE_URL: &str = "http://127.0.0.1:8766/api/v1";
pub const OPERATOR_URL_ENV: &str = "MYAGENT_DESKTOP_OPERATOR_URL";
pub const ADMIN_URL_ENV: &str = "MYAGENT_DESKTOP_ADMIN_URL";
pub const RUNTIME_SUBDIR: &str = "myagentd";
pub const BOOTSTRAP_FILENAME: &str = "bootstrap.json";
pub const ADMIN_TOKEN_FILENAME: &str = "admin-token.json";

/// Base URL del listener operatore (default loopback 8765).
pub fn operator_base_url() -> Result<String, NativeError> {
    let raw = std::env::var(OPERATOR_URL_ENV)
        .ok()
        .filter(|v| !v.trim().is_empty())
        .unwrap_or_else(|| DEFAULT_OPERATOR_BASE_URL.to_string());
    let cleaned = raw.trim().trim_end_matches('/').to_string();
    validate_operator_base_url(&cleaned)
        .map_err(|e| NativeError::new("invalid_operator_url", e))?;
    Ok(cleaned)
}

/// Base URL del listener admin (default loopback 8766, sempre loopback).
pub fn admin_base_url() -> Result<String, NativeError> {
    let raw = std::env::var(ADMIN_URL_ENV)
        .ok()
        .filter(|v| !v.trim().is_empty())
        .unwrap_or_else(|| DEFAULT_ADMIN_BASE_URL.to_string());
    let cleaned = raw.trim().trim_end_matches('/').to_string();
    validate_admin_base_url(&cleaned).map_err(|e| NativeError::new("invalid_admin_url", e))?;
    Ok(cleaned)
}

/// Per il tray/health: se la configurazione è invalida si ricade sul default.
pub fn operator_base_url_or_default() -> String {
    operator_base_url().unwrap_or_else(|_| DEFAULT_OPERATOR_BASE_URL.to_string())
}

/// URL http/https valido con host, senza credenziali/query/fragment.
fn parse_url(raw: &str) -> Result<url::Url, String> {
    let parsed = url::Url::parse(raw).map_err(|_| "URL non valido.".to_string())?;
    if parsed.scheme() != "http" && parsed.scheme() != "https" {
        return Err("Lo schema deve essere http o https.".to_string());
    }
    if !parsed.username().is_empty() || parsed.password().is_some() {
        return Err("L'URL non può contenere credenziali.".to_string());
    }
    if parsed.host_str().is_none() {
        return Err("L'URL deve avere un host.".to_string());
    }
    if parsed.query().is_some() || parsed.fragment().is_some() {
        return Err("L'URL non può contenere query o fragment.".to_string());
    }
    Ok(parsed)
}

/// L'admin listener deve restare su loopback (ADR-0012/ADR-0022).
pub fn validate_admin_base_url(raw: &str) -> Result<(), String> {
    let parsed = parse_url(raw)?;
    let host = parsed.host_str().unwrap_or_default();
    let loopback = host.eq_ignore_ascii_case("localhost")
        || host == "127.0.0.1"
        || host == "::1"
        || host == "[::1]";
    if !loopback {
        return Err(
            "L'admin listener è solo loopback: l'URL admin deve usare 127.0.0.1, localhost o ::1."
                .to_string(),
        );
    }
    Ok(())
}

/// L'operatore può essere loopback o un endpoint configurato dal guscio.
pub fn validate_operator_base_url(raw: &str) -> Result<(), String> {
    parse_url(raw).map(|_| ())
}

/// `$XDG_RUNTIME_DIR`, con fallback `/run/user/<euid>`.
pub fn runtime_dir() -> Result<PathBuf, NativeError> {
    if let Some(dir) = std::env::var_os("XDG_RUNTIME_DIR") {
        let path = PathBuf::from(dir);
        if !path.as_os_str().is_empty() && path.is_absolute() {
            return Ok(path);
        }
    }
    let fallback = PathBuf::from(format!("/run/user/{}", current_euid()));
    if fallback.is_absolute() {
        return Ok(fallback);
    }
    Err(NativeError::new(
        "runtime_dir_unavailable",
        "Runtime dir utente non disponibile (XDG_RUNTIME_DIR).",
    ))
}

/// Percorso del file bootstrap (0600) scritto da myagentd al primo avvio.
pub fn bootstrap_file_path(runtime_dir: &Path) -> PathBuf {
    runtime_dir.join(RUNTIME_SUBDIR).join(BOOTSTRAP_FILENAME)
}

/// Percorso del token monouso di step-up (0600) scritto da `myagentd admin-token`.
pub fn admin_token_file_path(runtime_dir: &Path) -> PathBuf {
    runtime_dir.join(RUNTIME_SUBDIR).join(ADMIN_TOKEN_FILENAME)
}

#[cfg(unix)]
pub fn current_euid() -> u32 {
    use std::os::unix::fs::MetadataExt;
    std::fs::metadata("/proc/self")
        .map(|m| m.uid())
        .unwrap_or(u32::MAX)
}

#[cfg(not(unix))]
pub fn current_euid() -> u32 {
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn admin_url_default_is_loopback() {
        assert!(validate_admin_base_url(DEFAULT_ADMIN_BASE_URL).is_ok());
    }

    #[test]
    fn admin_url_accepts_loopback_variants() {
        assert!(validate_admin_base_url("http://localhost:8766/api/v1").is_ok());
        assert!(validate_admin_base_url("http://127.0.0.1:8766/api/v1").is_ok());
        assert!(validate_admin_base_url("http://[::1]:8766/api/v1").is_ok());
    }

    #[test]
    fn admin_url_rejects_remote_hosts() {
        for raw in [
            "http://192.168.1.10:8766/api/v1",
            "http://example.com:8766/api/v1",
            "http://0.0.0.0:8766/api/v1",
            "http://127.0.0.2:8766/api/v1",
            "https://fedora.tailnet.ts.net/api/v1",
        ] {
            assert!(
                validate_admin_base_url(raw).is_err(),
                "dovrebbe rifiutare {raw}"
            );
        }
    }

    #[test]
    fn admin_url_rejects_credentials_and_other_schemes() {
        assert!(validate_admin_base_url("http://user:pass@127.0.0.1:8766/api/v1").is_err());
        assert!(validate_admin_base_url("file:///tmp/x").is_err());
        assert!(validate_admin_base_url("http://127.0.0.1:8766/api/v1?x=1").is_err());
        assert!(validate_admin_base_url("not a url").is_err());
    }

    #[test]
    fn operator_url_accepts_remote_but_not_credentials() {
        assert!(validate_operator_base_url("http://127.0.0.1:8765/api/v1").is_ok());
        assert!(validate_operator_base_url("https://fedora.tailnet.ts.net/api/v1").is_ok());
        assert!(validate_operator_base_url("http://user:pass@127.0.0.1:8765/api/v1").is_err());
    }

    #[test]
    fn secret_file_paths_live_in_daemon_runtime_dir() {
        let base = Path::new("/run/user/1000");
        assert_eq!(
            bootstrap_file_path(base),
            Path::new("/run/user/1000/myagentd/bootstrap.json")
        );
        assert_eq!(
            admin_token_file_path(base),
            Path::new("/run/user/1000/myagentd/admin-token.json")
        );
    }
}
