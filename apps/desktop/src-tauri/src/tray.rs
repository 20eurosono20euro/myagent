//! Tray icon e menu nativo (ADR-0023, ADR-0024).
//!
//! Menu: mostra/nascondi finestra, stato del servizio (systemd --user +
//! health loopback), avvia/ferma/riavvia `myagentd.service` tramite l'adapter
//! allowlistato, esci. La chiusura della finestra nasconde nel tray e non
//! ferma il servizio; l'arresto esplicito richiede una doppia conferma (5 s).

use crate::service::{self, ServiceAction, ServiceStatus};
use crate::state::QuitRequested;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{App, AppHandle, Emitter, Manager, Wry};

pub const TRAY_ID: &str = "myagent-tray";
pub const EVENT_SERVICE_STATUS: &str = "myagent:service-status";
pub const EVENT_SERVICE_ERROR: &str = "myagent:service-error";
pub const EVENT_NOTIFICATION: &str = "myagent:notification";

const STOP_CONFIRM_WINDOW: Duration = Duration::from_secs(5);
const STOP_CONFIRM_TEXT: &str = "Premi di nuovo per fermare (5 s)";

/// Stato gestito del tray: voce di stato, ultimo stato pubblicato, conferma stop.
pub struct TrayState {
    pub status_item: MenuItem<Wry>,
    pub last: Mutex<Option<ServiceStatus>>,
    pub stop_confirm_until: Mutex<Option<Instant>>,
}

/// Mostra e porta in primo piano la finestra principale.
pub fn show_main(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

/// Nasconde la finestra principale (il servizio continua a girare).
pub fn hide_main(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.hide();
    }
}

/// Crea tray e menu, registra lo stato e avvia il polling (5 s).
pub fn setup_tray(app: &mut App) -> tauri::Result<()> {
    let initial = service::status_snapshot();

    let show = MenuItem::with_id(app, "window.show", "Mostra finestra", true, None::<&str>)?;
    let hide = MenuItem::with_id(app, "window.hide", "Nascondi finestra", true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;
    let status = MenuItem::with_id(
        app,
        "service.status",
        initial.tray_label(),
        false,
        None::<&str>,
    )?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let start = MenuItem::with_id(app, "service.start", "Avvia servizio", true, None::<&str>)?;
    let stop = MenuItem::with_id(app, "service.stop", "Ferma servizio", true, None::<&str>)?;
    let restart = MenuItem::with_id(
        app,
        "service.restart",
        "Riavvia servizio",
        true,
        None::<&str>,
    )?;
    let sep3 = PredefinedMenuItem::separator(app)?;
    let quit = MenuItem::with_id(app, "app.quit", "Esci", true, None::<&str>)?;

    let menu = Menu::with_items(
        app,
        &[
            &show, &hide, &sep1, &status, &sep2, &start, &stop, &restart, &sep3, &quit,
        ],
    )?;

    let icon = tauri::image::Image::from_bytes(include_bytes!("../icons/32x32.png"))?;
    TrayIconBuilder::with_id(TRAY_ID)
        .icon(icon)
        .tooltip(format!("mYagent — {}", initial.tray_label()))
        .menu(&menu)
        .show_menu_on_left_click(true)
        .on_menu_event(handle_menu_event)
        .build(app)?;

    app.manage(TrayState {
        status_item: status,
        last: Mutex::new(Some(initial)),
        stop_confirm_until: Mutex::new(None),
    });

    let handle = app.handle().clone();
    std::thread::Builder::new()
        .name("myagent-tray-status".into())
        .spawn(move || loop {
            std::thread::sleep(Duration::from_secs(5));
            refresh_tray(&handle);
        })
        .ok();
    Ok(())
}

/// Pubblica lo stato sul tray e (solo se cambiato) alla WebView.
pub fn publish_status(app: &AppHandle, status: &ServiceStatus) {
    let Some(tray) = app.try_state::<TrayState>() else {
        return;
    };
    let changed = {
        let mut last = tray.last.lock().unwrap_or_else(|e| e.into_inner());
        let changed = last.as_ref() != Some(status);
        if changed {
            *last = Some(status.clone());
        }
        changed
    };
    let label = status.tray_label().to_string();
    // `set_text`/`set_tooltip` di Tauri dispatchano sul main thread.
    let _ = tray.status_item.set_text(&label);
    if let Some(icon) = app.tray_by_id(TRAY_ID) {
        let _ = icon.set_tooltip(Some(format!("mYagent — {label}")));
    }
    if changed {
        let _ = app.emit(EVENT_SERVICE_STATUS, status);
    }
}

/// Ricalcola lo stato (systemd + TCP loopback) e lo pubblica.
pub fn refresh_tray(app: &AppHandle) -> ServiceStatus {
    let status = service::status_snapshot();
    publish_status(app, &status);
    status
}

fn spawn_service_action(app: &AppHandle, action: ServiceAction) {
    let handle = app.clone();
    std::thread::Builder::new()
        .name("myagent-service-action".into())
        .spawn(move || {
            if let Err(err) = service::run_service_action(action) {
                let _ = handle.emit(EVENT_SERVICE_ERROR, &err);
            }
            refresh_tray(&handle);
        })
        .ok();
}

fn handle_menu_event(app: &AppHandle, event: tauri::menu::MenuEvent) {
    match event.id().as_ref() {
        "window.show" => show_main(app),
        "window.hide" => hide_main(app),
        "service.start" => spawn_service_action(app, ServiceAction::Start),
        "service.restart" => spawn_service_action(app, ServiceAction::Restart),
        "service.stop" => {
            let now = Instant::now();
            let confirmed = {
                let tray = app.state::<TrayState>();
                let mut until = tray
                    .stop_confirm_until
                    .lock()
                    .unwrap_or_else(|e| e.into_inner());
                match *until {
                    Some(deadline) if deadline > now => {
                        *until = None;
                        true
                    }
                    _ => {
                        *until = Some(now + STOP_CONFIRM_WINDOW);
                        false
                    }
                }
            };
            if confirmed {
                spawn_service_action(app, ServiceAction::Stop);
            } else {
                // Primo clic: chiede conferma e ripristina l'etichetta dopo 5 s.
                let tray = app.state::<TrayState>();
                let _ = tray.status_item.set_text(STOP_CONFIRM_TEXT);
                let handle = app.clone();
                std::thread::Builder::new()
                    .name("myagent-stop-confirm".into())
                    .spawn(move || {
                        std::thread::sleep(STOP_CONFIRM_WINDOW + Duration::from_millis(100));
                        let expired = {
                            let tray = handle.state::<TrayState>();
                            let mut until = tray
                                .stop_confirm_until
                                .lock()
                                .unwrap_or_else(|e| e.into_inner());
                            match *until {
                                Some(deadline) if Instant::now() >= deadline => {
                                    *until = None;
                                    true
                                }
                                _ => false,
                            }
                        };
                        if expired {
                            let label = handle
                                .try_state::<TrayState>()
                                .and_then(|tray| {
                                    tray.last
                                        .lock()
                                        .unwrap_or_else(|e| e.into_inner())
                                        .as_ref()
                                        .map(|s| s.tray_label().to_string())
                                })
                                .unwrap_or_else(|| "Servizio: sconosciuto".to_string());
                            if let Some(tray) = handle.try_state::<TrayState>() {
                                let _ = tray.status_item.set_text(&label);
                            }
                        }
                    })
                    .ok();
            }
        }
        "app.quit" => {
            // Esce dal guscio senza fermare il servizio: il daemon resta
            // gestito da systemd --user.
            app.state::<QuitRequested>().mark();
            app.exit(0);
        }
        _ => {}
    }
}
