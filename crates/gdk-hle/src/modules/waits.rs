//! Optional microsecond wait polling (`MACBOX_WAIT_SPIN_US`) for title-imported
//! non-alertable single-object waits (`WaitForSingleObject`, `WaitForSingleObjectEx`).
//!
//! Disabled by default (`0`): when unset or `0`, `waits::module()` is not
//! registered so title waits pass straight through to the host without any
//! wrapper overhead. When enabled (e.g. `MACBOX_WAIT_SPIN_US=50`), short waits
//! poll at `WAIT_POLL_INTERVAL` for up to `spin_us` microseconds (clamped at
//! `MAX_WAIT_SPIN_US = 200`) before blocking, cutting kernel wakeup latency
//! on high-FPS frames.
#![allow(non_snake_case)]

use std::hint::spin_loop;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

#[cfg(windows)]
use windows_sys::Win32::Foundation::HANDLE;
#[cfg(windows)]
use windows_sys::Win32::System::Threading::{
    WaitForSingleObject as host_wait_for_single_object,
    WaitForSingleObjectEx as host_wait_for_single_object_ex,
};

#[cfg(windows)]
use crate::{HleModule, hle_export};

/// Win32 `WAIT_TIMEOUT` status code (`0x0000_0102`).
#[cfg_attr(not(windows), allow(dead_code))]
const WAIT_TIMEOUT_STATUS: u32 = 258;
#[cfg(windows)]
const _: () = assert!(WAIT_TIMEOUT_STATUS == windows_sys::Win32::Foundation::WAIT_TIMEOUT);

/// Maximum spin window accepted from `MACBOX_WAIT_SPIN_US`. Longer windows
/// have diminishing returns and can steal CPU time from worker threads.
const MAX_WAIT_SPIN_US: u32 = 200;

/// Poll cadence while a wait is in its short spin window.
#[cfg_attr(not(windows), allow(dead_code))]
const WAIT_POLL_INTERVAL: Duration = Duration::from_micros(1);

/// Parse the opt-in spin window, keeping malformed and unset values off.
pub(crate) fn parse_wait_spin_us(raw: Option<&str>) -> u32 {
    raw.and_then(|value| value.trim().parse::<u32>().ok())
        .unwrap_or(0)
        .min(MAX_WAIT_SPIN_US)
}

/// The configured spin window in microseconds, cached once at initialization.
pub(crate) fn wait_spin_us() -> u32 {
    static SPIN_US: OnceLock<u32> = OnceLock::new();
    *SPIN_US.get_or_init(|| {
        let raw = std::env::var("MACBOX_WAIT_SPIN_US").ok();
        let requested = raw
            .as_deref()
            .and_then(|value| value.trim().parse::<u32>().ok());
        let spin_us = parse_wait_spin_us(raw.as_deref());

        if let Some(requested) = requested {
            if requested > MAX_WAIT_SPIN_US {
                tracing::warn!(
                    requested_us = requested,
                    max_us = MAX_WAIT_SPIN_US,
                    "MACBOX_WAIT_SPIN_US was clamped"
                );
            }
        } else if raw.is_some() {
            tracing::warn!("invalid MACBOX_WAIT_SPIN_US; wait polling remains disabled");
        }

        if spin_us != 0 {
            tracing::info!(
                spin_us,
                "opt-in title wait polling enabled (non-alertable single-object waits)"
            );
        }
        spin_us
    })
}

/// Whether `MACBOX_WAIT_SPIN_US` is enabled (non-zero).
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn enabled() -> bool {
    wait_spin_us() != 0
}

/// Poll a waitable object briefly before making the requested blocking wait.
///
/// A zero-timeout wait is not a peek: if the object is signaled, the call
/// performs the normal acquisition/auto-reset and that result belongs to
/// the caller. Only `WAIT_TIMEOUT` is safe to retry. If the object is signaled
/// after the last poll, it remains signaled for the final blocking wait.
#[inline]
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn wait_with_spin(
    timeout_ms: u32,
    spin_us: u32,
    mut wait: impl FnMut(u32) -> u32,
) -> u32 {
    if timeout_ms == 0 || spin_us == 0 {
        return wait(timeout_ms);
    }

    let deadline = Instant::now() + Duration::from_micros(u64::from(spin_us));
    let mut first_poll = true;
    loop {
        if !first_poll && Instant::now() >= deadline {
            break;
        }
        first_poll = false;

        let result = wait(0);
        if result != WAIT_TIMEOUT_STATUS {
            return result;
        }

        let now = Instant::now();
        if now >= deadline {
            break;
        }

        let next_poll = now + WAIT_POLL_INTERVAL;
        while {
            let now = Instant::now();
            now < next_poll && now < deadline
        } {
            spin_loop();
        }
    }

    wait(timeout_ms)
}

/// Alertable waits are passed straight through so APC delivery remains
/// the host API's responsibility.
#[inline]
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn wait_ex_with_spin(
    timeout_ms: u32,
    spin_us: u32,
    alertable: i32,
    mut wait: impl FnMut(u32, i32) -> u32,
) -> u32 {
    if alertable != 0 {
        return wait(timeout_ms, alertable);
    }

    wait_with_spin(timeout_ms, spin_us, |timeout| wait(timeout, alertable))
}

#[cfg(windows)]
extern "system" fn WaitForSingleObject(handle: HANDLE, timeout_ms: u32) -> u32 {
    wait_with_spin(timeout_ms, wait_spin_us(), |timeout| {
        // SAFETY: forwarded directly to the host synchronization wait API.
        unsafe { host_wait_for_single_object(handle, timeout) }
    })
}

#[cfg(windows)]
extern "system" fn WaitForSingleObjectEx(
    handle: HANDLE,
    timeout_ms: u32,
    alertable: i32,
) -> u32 {
    wait_ex_with_spin(
        timeout_ms,
        wait_spin_us(),
        alertable,
        |timeout, alertable| {
            // SAFETY: forwarded directly to the host synchronization wait API.
            unsafe { host_wait_for_single_object_ex(handle, timeout, alertable) }
        },
    )
}

#[cfg(windows)]
pub(crate) fn module() -> HleModule {
    HleModule {
        name: "waits",
        dlls: &["kernel32.dll", "kernelbase.dll", "api-ms-win-core-synch-*"],
        exports: vec![
            hle_export!(WaitForSingleObject),
            hle_export!(WaitForSingleObjectEx),
        ],
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const WAIT_OBJECT_0_STATUS: u32 = 0;

    #[test]
    fn spin_setting_is_off_by_default_and_bounded() {
        assert_eq!(parse_wait_spin_us(None), 0);
        assert_eq!(parse_wait_spin_us(Some("0")), 0);
        assert_eq!(parse_wait_spin_us(Some(" 50 ")), 50);
        assert_eq!(parse_wait_spin_us(Some("200")), 200);
        assert_eq!(parse_wait_spin_us(Some("201")), MAX_WAIT_SPIN_US);
        assert_eq!(parse_wait_spin_us(Some("not-a-number")), 0);
    }

    #[test]
    fn signaled_poll_result_is_returned_without_a_second_wait() {
        let mut calls = Vec::new();
        let result = wait_with_spin(100, 50, |timeout| {
            calls.push(timeout);
            WAIT_OBJECT_0_STATUS
        });

        assert_eq!(result, WAIT_OBJECT_0_STATUS);
        assert_eq!(calls, [0]);
    }

    #[test]
    fn zero_timeout_is_not_extended_by_the_spin_window() {
        let mut calls = Vec::new();
        let result = wait_with_spin(0, 50, |timeout| {
            calls.push(timeout);
            WAIT_TIMEOUT_STATUS
        });

        assert_eq!(result, WAIT_TIMEOUT_STATUS);
        assert_eq!(calls, [0]);
    }

    #[test]
    fn disabled_spin_uses_the_original_timeout_once() {
        let mut calls = Vec::new();
        let result = wait_with_spin(17, 0, |timeout| {
            calls.push(timeout);
            WAIT_TIMEOUT_STATUS
        });

        assert_eq!(result, WAIT_TIMEOUT_STATUS);
        assert_eq!(calls, [17]);
    }

    #[test]
    fn signal_during_spin_window_avoids_blocking_wait() {
        let mut calls = Vec::new();
        let result = wait_with_spin(17, 50_000, |timeout| {
            calls.push(timeout);
            if calls.len() >= 2 {
                WAIT_OBJECT_0_STATUS
            } else {
                WAIT_TIMEOUT_STATUS
            }
        });

        assert_eq!(result, WAIT_OBJECT_0_STATUS);
        assert_eq!(calls, [0, 0]);
    }

    #[test]
    fn final_wait_keeps_the_callers_original_timeout() {
        for original_timeout in [17, u32::MAX] {
            let mut calls = Vec::new();
            let result = wait_with_spin(original_timeout, 1, |timeout| {
                calls.push(timeout);
                if timeout == 0 {
                    WAIT_TIMEOUT_STATUS
                } else {
                    WAIT_OBJECT_0_STATUS
                }
            });

            assert_eq!(result, WAIT_OBJECT_0_STATUS);
            assert_eq!(calls.first(), Some(&0));
            assert_eq!(calls.last(), Some(&original_timeout));
        }
    }

    #[test]
    fn non_timeout_statuses_are_returned_without_retrying() {
        for status in [0x80, u32::MAX] {
            let mut calls = 0;
            let result = wait_with_spin(17, 50, |_| {
                calls += 1;
                status
            });

            assert_eq!(result, status);
            assert_eq!(calls, 1);
        }
    }

    #[test]
    fn alertable_waits_bypass_polling() {
        let mut calls = Vec::new();
        let result = wait_ex_with_spin(17, 50, 1, |timeout, alertable| {
            calls.push((timeout, alertable));
            WAIT_TIMEOUT_STATUS
        });

        assert_eq!(result, WAIT_TIMEOUT_STATUS);
        assert_eq!(calls, [(17, 1)]);
    }

    #[cfg(windows)]
    #[test]
    fn auto_reset_event_poll_consumes_the_signal_exactly_once() {
        use windows_sys::Win32::Foundation::{CloseHandle, WAIT_OBJECT_0, WAIT_TIMEOUT};
        use windows_sys::Win32::System::Threading::{CreateEventW, SetEvent};

        // SAFETY: create and close an event owned by this test.
        let event = unsafe { CreateEventW(std::ptr::null(), 0, 0, std::ptr::null()) };
        assert!(!event.is_null());
        // SAFETY: event is valid and owned by this test.
        assert_ne!(unsafe { SetEvent(event) }, 0);

        let result = wait_ex_with_spin(u32::MAX, 50, 0, |timeout, alertable| {
            // SAFETY: event handle is valid for the duration of this test.
            unsafe { host_wait_for_single_object_ex(event, timeout, alertable) }
        });
        assert_eq!(result, WAIT_OBJECT_0);

        // SAFETY: event remains valid until CloseHandle below.
        assert_eq!(
            unsafe { host_wait_for_single_object(event, 0) },
            WAIT_TIMEOUT
        );
        // SAFETY: close the handle created above.
        assert_ne!(unsafe { CloseHandle(event) }, 0);
    }

    #[cfg(windows)]
    #[test]
    fn abandoned_mutex_result_is_returned_and_ownership_is_granted_once() {
        use windows_sys::Win32::Foundation::{CloseHandle, WAIT_OBJECT_0};
        use windows_sys::Win32::System::Threading::{CreateMutexW, ReleaseMutex};

        // SAFETY: create and close a mutex owned by this test.
        let mutex = unsafe { CreateMutexW(std::ptr::null(), 0, std::ptr::null()) };
        assert!(!mutex.is_null());

        let mutex_handle = mutex as usize;
        let owner = std::thread::spawn(move || {
            // SAFETY: the parent keeps the mutex handle open until this thread joins.
            assert_eq!(
                unsafe { host_wait_for_single_object(mutex_handle as HANDLE, u32::MAX) },
                WAIT_OBJECT_0
            );
        });
        owner.join().expect("mutex owner thread");

        let mut calls = Vec::new();
        let result = wait_ex_with_spin(1_000, 50, 0, |timeout, alertable| {
            calls.push(timeout);
            // SAFETY: the mutex remains valid and is not owned by another thread.
            unsafe { host_wait_for_single_object_ex(mutex, timeout, alertable) }
        });

        assert_eq!(result, 0x80); // WAIT_ABANDONED_0
        assert_eq!(calls, [0]);
        // SAFETY: WAIT_ABANDONED granted ownership to this thread.
        assert_ne!(unsafe { ReleaseMutex(mutex) }, 0);
        // SAFETY: close the mutex created above.
        assert_ne!(unsafe { CloseHandle(mutex) }, 0);
    }

    #[cfg(windows)]
    #[test]
    fn signal_after_the_spin_window_is_seen_by_the_final_wait() {
        use windows_sys::Win32::Foundation::{CloseHandle, WAIT_OBJECT_0};
        use windows_sys::Win32::System::Threading::{CreateEventW, SetEvent};

        // SAFETY: create an event shared with the signaling test thread.
        let event = unsafe { CreateEventW(std::ptr::null(), 0, 0, std::ptr::null()) };
        assert!(!event.is_null());

        let signal_handle = event as usize;
        let signaler = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(5));
            // SAFETY: the parent keeps the event alive until this thread joins.
            assert_ne!(unsafe { SetEvent(signal_handle as HANDLE) }, 0);
        });

        let result = wait_ex_with_spin(1_000, 50, 0, |timeout, alertable| {
            // SAFETY: event handle remains valid until CloseHandle below.
            unsafe { host_wait_for_single_object_ex(event, timeout, alertable) }
        });
        assert_eq!(result, WAIT_OBJECT_0);
        signaler.join().expect("event signaler thread");

        // SAFETY: close the handle created above after the signaler has joined.
        assert_ne!(unsafe { CloseHandle(event) }, 0);
    }
}
