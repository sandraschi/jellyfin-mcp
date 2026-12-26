use std::fs;
use std::io::{BufRead, BufReader, Read};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager, path::BaseDirectory};

pub struct BackendProcess(pub Mutex<Option<Child>>);

const BACKEND_NAME: &str = "jellyfin-mcp-backend.exe";
/// Port of the installed app (jellyfin-mcp-native in WEBAPP_PORTS.md). The dev server uses
/// 10934. native/build.ps1 reads this line and builds the webapp with the same port.
const BACKEND_PORT: u16 = 11334;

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

/// Writes the backend's output to backend-spawn.log. The pipe must be read, or a full
/// buffer would stop the backend.
fn copy_to_log<R: Read + Send + 'static>(stream: R, app: AppHandle) {
    thread::spawn(move || {
        for line in BufReader::new(stream).split(b'\n').map_while(Result::ok) {
            log_line(&app, String::from_utf8_lossy(&line).trim_end());
        }
    });
}

pub fn spawn_backend(app: AppHandle, state: &BackendProcess) -> Result<String, String> {
    stop_managed_child(state);
    let path = materialize_backend(&app)?;
    stop_leftover_backend(&path);

    let addr = SocketAddr::from(([127, 0, 0, 1], BACKEND_PORT));
    // The check below only sees that something answers on the port, so another server
    // there would pass for this app's backend.
    if TcpStream::connect_timeout(&addr, Duration::from_millis(500)).is_ok() {
        let msg = format!("Port {BACKEND_PORT} is in use by another program");
        log_line(&app, &msg);
        return Err(msg);
    }

    // A folder the user can write to; the install folder is the fallback.
    let workdir = app
        .path()
        .app_local_data_dir()
        .ok()
        .filter(|dir| fs::create_dir_all(dir).is_ok())
        .or_else(|| path.parent().map(PathBuf::from))
        .unwrap_or_else(|| PathBuf::from("."));
    log_line(&app, &format!("spawning {} on port {BACKEND_PORT}", path.display()));

    let mut cmd = Command::new(&path);
    cmd
        .args(["--http", "--host", "127.0.0.1", "--port", &BACKEND_PORT.to_string()])
        .current_dir(&workdir)
        .env("JELLYFIN_TAURI", "1")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW, or a terminal opens next to the app
    }
    let mut child = cmd.spawn().map_err(|e| {
        let msg = format!("spawn failed: {e}");
        log_line(&app, &msg);
        msg
    })?;
    if let Some(out) = child.stdout.take() {
        copy_to_log(out, app.clone());
    }
    if let Some(err) = child.stderr.take() {
        copy_to_log(err, app.clone());
    }
    state.0.lock().unwrap().replace(child);

    let app_health = app.clone();
    thread::spawn(move || {
        for _ in 0..30 {
            thread::sleep(Duration::from_secs(2));
            if TcpStream::connect_timeout(&addr, Duration::from_secs(2)).is_ok() {
                log_line(&app_health, &format!("backend answers on port {BACKEND_PORT}"));
                let _ = app_health.emit("backend-status", "ready");
                return;
            }
        }
        let _ = app_health.emit("backend-status", "error: backend not reachable");
    });

    Ok(format!("Backend starting on port {BACKEND_PORT}"))
}
