//! Tauri 2 application bootstrap and IPC command registry.

mod credentials;
mod sidecar;

use sidecar::{BackendConnectionInfo, SidecarManager};
use tauri::{Manager, RunEvent};

#[tauri::command]
fn get_backend_connection(state: tauri::State<'_, SidecarManager>) -> BackendConnectionInfo {
    state.connection_info()
}

#[tauri::command]
fn get_backend_status(state: tauri::State<'_, SidecarManager>) -> BackendConnectionInfo {
    state.connection_info()
}

#[tauri::command]
fn restart_backend(state: tauri::State<'_, SidecarManager>) -> Result<BackendConnectionInfo, String> {
    state.restart()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let sidecar_manager = SidecarManager::new();
    let app_sidecar = sidecar_manager.clone();

    let app = tauri::Builder::default()
        .manage(sidecar_manager.clone())
        .setup(move |_app| {
            let mgr = sidecar_manager.clone();
            std::thread::spawn(move || {
                let _ = mgr.start_and_monitor();
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_backend_connection,
            get_backend_status,
            restart_backend,
            credentials::store_secret,
            credentials::read_secret,
            credentials::delete_secret
        ])
        .build(tauri::generate_context!())
        .expect("error while building SENTINEL AI desktop application");

    app.run(move |_app_handle, event| {
        if let RunEvent::ExitRequested { .. } | RunEvent::Exit = event {
            app_sidecar.shutdown();
        }
    });
}
