use std::fs;
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::str::FromStr;
use std::sync::Mutex;
use std::thread;
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager, path::BaseDirectory};

pub struct BackendProcess(pub Mutex<Option<Child>>);

const BACKEND_NAME: &str = "jellyfin-mcp-backend.exe";

fn dev_backend_path() -> Option<PathBuf> {
    if !cfg!(debug_assertions) { return None; }
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("binaries")
        .join(BACKEND_NAME);
    path.exists().then_some(path)
}

fn resolve_bundled_backend(app: &AppHandle) -> Result<PathBuf, String> {
    let mut tried = Vec::new();
    if let Ok(path) = app.path().resolve(BACKEND_NAME, BaseDirectory::Resource) {
        tried.push(path.display().to_string());
        if path.exists() { return Ok(path); }
    }
    let resources_path = format!("resources/{BACKEND_NAME}");
    if let Ok(path) = app.path().resolve(&resources_path, BaseDirectory::Resource) {
        tried.push(path.display().to_string());
        if path.exists() { return Ok(path); }
    }
    Err(format!("bundled backend missing (tried: {})", tried.join("; ")))
}

fn log_line(app: &AppHandle, message: &str) {
    eprintln!("[backend] {message}");
    if let Ok(dir) = app.path().app_log_dir() {
        let _ = fs::create_dir_all(&dir);
        let log_path = dir.join("backend-spawn.log");
        if let Ok(mut file) = fs::OpenOptions::new().create(true).append(true).open(log_path) {
            use std::io::Write;
            let _ = writeln!(file, "{message}");
        }
    }
}

pub fn materialize_backend(app: &AppHandle) -> Result<PathBuf, String> {
    if let Some(dev_path) = dev_backend_path() {
        log_line(app, &format!("using dev backend: {}", dev_path.display()));
        return Ok(dev_path);
    }
    let bundled = resolve_bundled_backend(app)?;
    log_line(app, &format!("using bundled backend: {}", bundled.display()));
    // Strip Windows extended-length prefix
    let s = bundled.to_string_lossy().to_string();
    let clean = s.strip_prefix("\\\\?\\").map(PathBuf::from).unwrap_or(bundled.clone());
    Ok(clean)
}

/// Stops the backend with its whole process tree: the PyInstaller onefile exe is only a
/// launcher, and killing it alone leaves the real server running (BUG-136).
pub fn stop_managed_child(state: &BackendProcess) {
    if let Some(mut child) = state.0.lock().unwrap().take() {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            // Before kill(): once the launcher is gone, /T cannot find the server through it.
            let _ = Command::new("taskkill")
                .args(["/F", "/T", "/PID", &child.id().to_string()])
                .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

/// Stops a backend that an earlier run of this app left behind: after a crash, or from a
/// version that stopped only the launcher (BUG-136). Without this the app would use that old
/// server, also after an update.
///
/// Only processes started from this app's own backend file whose parent has ended count as
/// left behind. A dev server, a service or a second open window is not touched.
fn stop_leftover_backend(backend_path: &std::path::Path) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const SCRIPT: &str = "$all = Get-CimInstance Win32_Process; \
            $left = foreach ($p in $all) { \
                if ($p.ExecutablePath -ne $env:LEFTOVER_EXE) { continue }; \
                $parent = $all | Where-Object ProcessId -eq $p.ParentProcessId; \
                if (-not $parent -or $parent.CreationDate -gt $p.CreationDate) { $p.ProcessId } \
            }; \
            foreach ($id in $left) { taskkill.exe /F /T /PID $id }; \
            if ($left) { Start-Sleep -Milliseconds 500 }";
        let exe = backend_path.to_string_lossy();
        let _ = Command::new("powershell.exe")
            .args(["-NoProfile", "-Command", SCRIPT])
            .env("LEFTOVER_EXE", exe.strip_prefix(r"\\?\").unwrap_or(&exe))
            .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
}

pub fn spawn_backend(app: AppHandle, state: &BackendProcess) -> Result<String, String> {
    stop_managed_child(state);
    let path = materialize_backend(&app)?;
    stop_leftover_backend(&path);

    let addr = SocketAddr::from_str("127.0.0.1:10934").unwrap();
    // The check below only sees that something answers on the port, so another server
    // there would pass for this app's backend.
    if TcpStream::connect_timeout(&addr, Duration::from_millis(500)).is_ok() {
        let msg = "Port 10934 is in use by another program".to_string();
        log_line(&app, &msg);
        return Err(msg);
    }

    let mut cmd = Command::new(&path);
    cmd
        .args(["--http", "--port", "10934"])
        .env("JELLYFIN_TAURI", "1")
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    let child = cmd.spawn().map_err(|e| format!("spawn failed: {e}"))?;
    state.0.lock().unwrap().replace(child);

    let app_health = app.clone();
    thread::spawn(move || {
        for attempt in 0..30 {
            thread::sleep(Duration::from_secs(2));
            if TcpStream::connect_timeout(&addr, Duration::from_secs(2)).is_ok() {
                let _ = app_health.emit("backend-status", "ready");
                return;
            }
        }
        let _ = app_health.emit("backend-status", "error: backend not reachable");
    });

    Ok("Backend starting on port 10934".into())
}
