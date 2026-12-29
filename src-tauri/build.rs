fn main() {
    if let Err(error) = tauri_build::try_build(tauri_build::Attributes::default()) {
        panic!("tauri-build failed: {error:?}");
    }
}
