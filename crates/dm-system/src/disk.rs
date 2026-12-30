//! Free space on the drive that holds a folder.

use std::path::Path;

/// Bytes the current user may still write on the drive holding `path`
/// (the nearest folder that exists). `None` where it cannot be read.
pub fn free_space(path: &Path) -> Option<u64> {
    let existing = path.ancestors().find(|candidate| candidate.is_dir())?;
    platform::free_space(existing)
}

#[cfg(windows)]
mod platform {
    use std::{os::windows::ffi::OsStrExt, path::Path};
    use windows_sys::Win32::Storage::FileSystem::GetDiskFreeSpaceExW;

    pub fn free_space(path: &Path) -> Option<u64> {
        let wide: Vec<u16> = path.as_os_str().encode_wide().chain(Some(0)).collect();
        let mut available: u64 = 0;
        // SAFETY: `wide` is a NUL-terminated UTF-16 path that outlives the
        // call, and the output pointer refers to a live u64. The other two
        // outputs are optional and passed as null.
        let ok = unsafe {
            GetDiskFreeSpaceExW(
                wide.as_ptr(),
                &mut available,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            )
        };
        (ok != 0).then_some(available)
    }
}

#[cfg(unix)]
mod platform {
    use std::{ffi::CString, mem::MaybeUninit, os::unix::ffi::OsStrExt, path::Path};

    pub fn free_space(path: &Path) -> Option<u64> {
        let path = CString::new(path.as_os_str().as_bytes()).ok()?;
        let mut stats = MaybeUninit::<libc::statvfs>::uninit();
        // SAFETY: `path` is NUL-terminated and outlives the call; `stats`
        // is written by statvfs and only read after it reports success.
        let stats = unsafe {
            if libc::statvfs(path.as_ptr(), stats.as_mut_ptr()) != 0 {
                return None;
            }
            stats.assume_init()
        };
        // Blocks available to an unprivileged user, as `df` reports them.
        #[allow(clippy::unnecessary_cast)]
        Some(stats.f_bavail as u64 * stats.f_frsize as u64)
    }
}

#[cfg(not(any(windows, unix)))]
mod platform {
    use std::path::Path;

    pub fn free_space(_path: &Path) -> Option<u64> {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_missing_folder_is_measured_on_its_nearest_existing_parent() {
        let directory = std::env::temp_dir();
        let deep = directory.join("rud-not-here").join("still-not");
        let deep_free = free_space(&deep);
        let dir_free = free_space(&directory);
        if cfg!(any(windows, unix)) {
            let deep_bytes = deep_free.expect("deep missing path should resolve to parent");
            let dir_bytes = dir_free.expect("temp dir free space should be readable");
            assert!(dir_bytes > 0);
            // Live CI runners can allocate or free a few blocks between back-to-back calls.
            assert!(
                deep_bytes.abs_diff(dir_bytes) <= 64 * 1024 * 1024,
                "expected same filesystem free space: deep={deep_bytes}, dir={dir_bytes}"
            );
        } else {
            assert_eq!(deep_free, dir_free);
        }
    }
}
