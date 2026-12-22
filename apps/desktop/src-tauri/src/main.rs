#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

//! mYagent desktop shell — Tauri 2 (ADR-0001, ADR-0023, ADR-0024).
//!
//! Il guscio è un client nativo del daemon `myagentd` (`systemd --user`):
//! - tray con stato servizio e avvio/arresto/riavvio allowlistati;
//! - chiusura finestra = nascondi nel tray (non ferma il servizio);
//! - comandi nativi per bootstrap, step-up, refresh e keyring (ADR-0022);
//! - notifiche native e autostart tramite plugin, senza esporre i plugin al JS;
//! - capability minima (`core:default`) e CSP ristretta ai listener loopback.

mod auth;
mod commands;
mod config;
mod error;
mod service;
mod state;
mod tray;

use state::{AppState, QuitRequested};
use tauri::Manager;
use tauri_plugin_autostart::MacosLauncher;

fn main() {
    tauri::Builder::default()
        // Seconda istanza: porta in primo piano la finestra esistente.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            tray::show_main(app);
        }))
        // Notifiche di sistema (usate solo dai comandi nativi, non dal JS).
        .plugin(tauri_plugin_notification::init())
        // Autostart al login; l'app parte nascosta nel tray con `--hidden`.
        .plugin(tauri_plugin_autostart::init(
            MacosLauncher::LaunchAgent,
            Some(vec!["--hidden"]),
        ))
        .setup(|app| {
            app.manage(AppState::new()?);
            app.manage(QuitRequested::new());
            tray::setup_tray(app)?;

            if let Some(window) = app.get_webview_window("main") {
                // Chiusura finestra = nascondi nel tray; solo "Esci" termina il
                // guscio. In ogni caso il servizio myagentd non viene fermato.
                let handle = window.clone();
                window.on_window_event(move |event| {
                    if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                        let quitting = handle
                            .app_handle()
                            .try_state::<QuitRequested>()
                            .map(|flag| flag.is_set())
                            .unwrap_or(false);
                        if !quitting {
                            api.prevent_close();
                            let _ = handle.hide();
                        }
                    }
                });
                if std::env::args().any(|arg| arg == "--hidden") {
                    let _ = window.hide();
                }
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            auth::native_bootstrap,
            auth::native_step_up,
            auth::native_refresh,
            auth::keyring_save_session,
            auth::keyring_load_session,
            auth::keyring_clear_session,
            commands::native_notify,
            commands::autostart_get,
            commands::autostart_set,
            service::service_status,
            service::service_action,
        ])
        .run(tauri::generate_context!())
        .expect("error while running mYagent");
}
