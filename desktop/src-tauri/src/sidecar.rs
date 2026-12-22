//! Managed Python FastAPI sidecar lifecycle: ephemeral port binding,
//! cryptographic IPC token generation, health monitoring, crash recovery,
//! and clean shutdown.

use rand::RngCore;
use serde::Serialize;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::io::AsRawHandle;
#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[derive(Clone, Serialize)]
pub struct BackendConnectionInfo {
    pub base_url: String,
    pub ipc_token: Option<String>,
    pub port: u16,
    pub mode: String,
    pub status: String,
    pub last_error: Option<String>,
}

struct SidecarInner {
    port: u16,
    ipc_token: String,
    status: String,
    last_error: Option<String>,
    child: Option<Child>,
    shutting_down: bool,
    restart_count: u32,
    #[cfg(windows)]
    job_handle: Option<isize>,
}

#[derive(Clone)]
pub struct SidecarManager {
    inner: Arc<Mutex<SidecarInner>>,
}

impl SidecarManager {
    pub fn new() -> Self {
        Self {
            inner: Arc::new(Mutex::new(SidecarInner {
                port: 0,
                ipc_token: generate_ipc_token(),
                status: "starting".to_string(),
                last_error: None,
                child: None,
                shutting_down: false,
                restart_count: 0,
                #[cfg(windows)]
                job_handle: None,
            })),
        }
    }

    pub fn connection_info(&self) -> BackendConnectionInfo {
        let guard = self.inner.lock().expect("sidecar lock poisoned");
        BackendConnectionInfo {
            base_url: format!("http://127.0.0.1:{}", guard.port),
            ipc_token: Some(guard.ipc_token.clone()),
            port: guard.port,
            mode: "tauri".to_string(),
            status: guard.status.clone(),
            last_error: guard.last_error.clone(),
        }
    }

    pub fn start_and_monitor(&self) -> Result<(), String> {
        self.spawn_backend()?;
        let manager = self.clone();
        std::thread::spawn(move || manager.monitor_loop());
        Ok(())
    }

    pub fn restart(&self) -> Result<BackendConnectionInfo, String> {
        self.stop_child_only();
        self.spawn_backend()?;
        Ok(self.connection_info())
    }

    pub fn shutdown(&self) {
        {
            let mut guard = self.inner.lock().expect("sidecar lock poisoned");
            guard.shutting_down = true;
            guard.status = "stopped".to_string();
        }
        self.stop_child_only();
    }

    fn stop_child_only(&self) {
        let port_and_token = {
            let guard = self.inner.lock().expect("sidecar lock poisoned");
            if guard.port > 0 {
                Some((guard.port, guard.ipc_token.clone()))
            } else {
                None
            }
        };
        if let Some((port, token)) = port_and_token {
            let _ = request_graceful_shutdown(port, &token);
            std::thread::sleep(Duration::from_millis(300));
        }

        let mut guard = self.inner.lock().expect("sidecar lock poisoned");
        if let Some(mut child) = guard.child.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
        #[cfg(windows)]
        if let Some(job) = guard.job_handle.take() {
            unsafe {
                windows_sys::Win32::Foundation::CloseHandle(job as *mut core::ffi::c_void);
            }
        }
    }

    fn spawn_backend(&self) -> Result<(), String> {
        let port = allocate_ephemeral_port()?;
        let ipc_token = {
            let mut guard = self.inner.lock().expect("sidecar lock poisoned");
            guard.port = port;
            guard.status = "starting".to_string();
            guard.last_error = None;
            guard.ipc_token.clone()
        };

        let (program, args, work_dir) = resolve_backend_command(port);
        let mut cmd = Command::new(&program);
        cmd.args(&args)
            .current_dir(&work_dir)
            .env("SENTINEL_HOST", "127.0.0.1")
            .env("SENTINEL_PORT", port.to_string())
            .env("SENTINEL_IPC_TOKEN", &ipc_token)
            .env("SENTINEL_REQUIRE_IPC_TOKEN", "true")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());

        #[cfg(windows)]
        {
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let child = cmd
            .spawn()
            .map_err(|e| format!("Failed to spawn Python backend ({:?}): {}", program, e))?;

        #[cfg(windows)]
        let job_handle = attach_to_kill_on_close_job(&child);

        {
            let mut guard = self.inner.lock().expect("sidecar lock poisoned");
            guard.child = Some(child);
            #[cfg(windows)]
            {
                guard.job_handle = job_handle;
            }
        }

        // Wait up to 20s for /api/v1/health readiness
        let deadline = Instant::now() + Duration::from_secs(20);
        while Instant::now() < deadline {
            if check_local_health(port) {
                let mut guard = self.inner.lock().expect("sidecar lock poisoned");
                guard.status = "healthy".to_string();
                guard.last_error = None;
                return Ok(());
            }
            std::thread::sleep(Duration::from_millis(250));
        }

        let mut guard = self.inner.lock().expect("sidecar lock poisoned");
        guard.status = "degraded".to_string();
        guard.last_error = Some("Backend sidecar health check timed out during startup.".to_string());
        Err("Backend health check timed out.".to_string())
    }

    fn monitor_loop(&self) {
        loop {
            std::thread::sleep(Duration::from_secs(5));
            let (shutting_down, port, exited) = {
                let mut guard = self.inner.lock().expect("sidecar lock poisoned");
                if guard.shutting_down {
                    return;
                }
                let exited = match guard.child.as_mut() {
                    Some(child) => matches!(child.try_wait(), Ok(Some(_))),
                    None => true,
                };
                (guard.shutting_down, guard.port, exited)
            };

            if shutting_down {
                return;
            }

            if exited || !check_local_health(port) {
                let should_restart = {
                    let mut guard = self.inner.lock().expect("sidecar lock poisoned");
                    guard.status = "restarting".to_string();
                    guard.restart_count += 1;
                    guard.restart_count <= 5
                };

                if should_restart {
                    self.stop_child_only();
                    let _ = self.spawn_backend();
                } else {
                    let mut guard = self.inner.lock().expect("sidecar lock poisoned");
                    guard.status = "stopped".to_string();
                    guard.last_error = Some("Backend exceeded automatic restart limit.".to_string());
                    return;
                }
            } else {
                let mut guard = self.inner.lock().expect("sidecar lock poisoned");
                guard.status = "healthy".to_string();
                guard.restart_count = 0;
            }
        }
    }
}

fn generate_ipc_token() -> String {
    let mut bytes = [0u8; 32];
    rand::thread_rng().fill_bytes(&mut bytes);
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}

fn allocate_ephemeral_port() -> Result<u16, String> {
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    drop(listener);
    Ok(port)
}

fn check_local_health(port: u16) -> bool {
    if port == 0 {
        return false;
    }
    let addr = format!("127.0.0.1:{}", port);
    let Ok(mut stream) = TcpStream::connect_timeout(
        &addr.parse().expect("valid localhost socket"),
        Duration::from_millis(800),
    ) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(800)));
    let req = format!(
        "GET /api/v1/health HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nConnection: close\r\n\r\n",
        port
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 256];
    match stream.read(&mut buf) {
        Ok(n) if n > 0 => {
            let head = String::from_utf8_lossy(&buf[..n]);
            head.starts_with("HTTP/1.1 200") || head.starts_with("HTTP/1.0 200")
        }
        _ => false,
    }
}

fn request_graceful_shutdown(port: u16, ipc_token: &str) -> bool {
    let addr = format!("127.0.0.1:{}", port);
    let Ok(mut stream) = TcpStream::connect_timeout(
        &addr.parse().expect("valid localhost socket"),
        Duration::from_millis(500),
    ) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
    let req = format!(
        "POST /api/v1/system/shutdown HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nX-Sentinel-Token: {}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
        port, ipc_token
    );
    stream.write_all(req.as_bytes()).is_ok()
}

fn resolve_backend_command(port: u16) -> (PathBuf, Vec<String>, PathBuf) {
    // 1. Production packaged sidecar alongside executable
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let bundled = dir.join(if cfg!(windows) {
                "sentinel-backend.exe"
            } else {
                "sentinel-backend"
            });
            if bundled.exists() {
                return (
                    bundled,
                    vec!["--host".into(), "127.0.0.1".into(), "--port".into(), port.to_string()],
                    dir.to_path_buf(),
                );
            }
        }
    }

    // 2. Development workspace .venv
    let cwd = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    let root = if cwd.ends_with("src-tauri") {
        cwd.parent().and_then(|p| p.parent()).unwrap_or(&cwd).to_path_buf()
    } else if cwd.ends_with("desktop") {
        cwd.parent().unwrap_or(&cwd).to_path_buf()
    } else {
        cwd
    };

    let venv_python = if cfg!(windows) {
        root.join(".venv").join("Scripts").join("python.exe")
    } else {
        root.join(".venv").join("bin").join("python")
    };

    let python = if venv_python.exists() {
        venv_python
    } else {
        PathBuf::from(if cfg!(windows) { "python.exe" } else { "python3" })
    };

    (
        python,
        vec![
            "-m".into(),
            "uvicorn".into(),
            "backend.main:app".into(),
            "--host".into(),
            "127.0.0.1".into(),
            "--port".into(),
            port.to_string(),
        ],
        root,
    )
}

#[cfg(windows)]
fn attach_to_kill_on_close_job(child: &Child) -> Option<isize> {
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    unsafe {
        let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
        if job.is_null() {
            return None;
        }
        let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        let ok = SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            &info as *const _ as *const core::ffi::c_void,
            std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
        );
        if ok == 0 {
            windows_sys::Win32::Foundation::CloseHandle(job);
            return None;
        }
        let proc_handle = child.as_raw_handle() as *mut core::ffi::c_void;
        if AssignProcessToJobObject(job, proc_handle) == 0 {
            windows_sys::Win32::Foundation::CloseHandle(job);
            return None;
        }
        Some(job as isize)
    }
}
