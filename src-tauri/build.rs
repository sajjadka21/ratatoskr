use std::path::Path;

fn describe(path: &Path) -> String {
    match std::fs::symlink_metadata(path) {
        Ok(meta) => format!(
            "{}: dir={}, file={}, symlink={}",
            path.display(),
            meta.is_dir(),
            meta.is_file(),
            meta.file_type().is_symlink()
        ),
        Err(err) => format!("{}: err={err}", path.display()),
    }
}

fn main() {
    if let Err(error) = tauri_build::try_build(tauri_build::Attributes::default()) {
        eprintln!("=== tauri-build diagnostic ===");
        eprintln!("cwd: {:?}", std::env::current_dir());
        eprintln!("OUT_DIR: {:?}", std::env::var_os("OUT_DIR"));
        eprintln!("TAURI_CONFIG: {:?}", std::env::var_os("TAURI_CONFIG"));
        if let Ok(out_dir) = std::env::var("OUT_DIR") {
            let out = Path::new(&out_dir);
            if let Some(target_dir) = out.ancestors().nth(3) {
                eprintln!("target_dir: {}", target_dir.display());
                for name in ["dm-native-host", "tosk", "extras", "browser-extension"] {
                    eprintln!("  {}", describe(&target_dir.join(name)));
                }
            }
        }
        for rel in [
            "bin-linux/dm-native-host",
            "bin-linux/tosk",
            "extras-linux",
            "extras",
            "../browser-extension",
        ] {
            eprintln!("  {}", describe(Path::new(rel)));
        }
        let bt = std::backtrace::Backtrace::force_capture().to_string();
        for line in bt.lines().take(28) {
            eprintln!("{line}");
        }
        panic!("tauri-build failed: {error:?}");
    }
}

