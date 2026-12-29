// The few things that only Windows itself can do.
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{ffi::c_void, os::windows::process::CommandExt, path::Path, process::Command};
use windows_sys::Win32::{Media::Audio::*, System::Power::*, UI::WindowsAndMessaging::*};

const NO_WINDOW: u32 = 0x0800_0000;

#[derive(Clone, Copy)]
pub enum Buttons { Ok, OkCancel, YesNo }

fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain([0]).collect() }

fn handle(window: Option<&slint::Window>) -> *mut c_void {
    let handle = window.map(|w| w.window_handle());
    match handle.as_ref().and_then(|h| h.window_handle().ok()).map(|h| h.as_raw()) {
        Some(RawWindowHandle::Win32(h)) => h.hwnd.get() as *mut c_void,
        _ => std::ptr::null_mut(),
    }
}
/// A question in Windows' own box. True for OK and Yes.
pub fn ask(window: Option<&slint::Window>, title: &str, text: &str, buttons: Buttons) -> bool {
    let kind = match buttons { Buttons::Ok => MB_OK, Buttons::OkCancel => MB_OKCANCEL, Buttons::YesNo => MB_YESNO };
    let answer = unsafe { MessageBoxW(handle(window), wide(text).as_ptr(), wide(title).as_ptr(), kind | MB_TASKMODAL) };
    answer == IDOK || answer == IDYES
}
/// Lights up the button in the taskbar until the window is looked at.
pub fn call_attention(window: &slint::Window) {
    let info = FLASHWINFO { cbSize: size_of::<FLASHWINFO>() as u32, hwnd: handle(Some(window)), dwFlags: FLASHW_TRAY | FLASHW_TIMERNOFG, uCount: 3, dwTimeout: 0 };
    unsafe { FlashWindowEx(&info) };
}
pub fn play(wav: &Path) {
    unsafe { PlaySoundW(wide(&wav.to_string_lossy()).as_ptr(), std::ptr::null_mut(), SND_FILENAME | SND_ASYNC | SND_NODEFAULT) };
}
/// Keeps the PC awake while it works.
pub fn stay_awake(on: bool) {
    unsafe { SetThreadExecutionState(if on { ES_CONTINUOUS | ES_SYSTEM_REQUIRED } else { ES_CONTINUOUS }) };
}
pub fn hidden(program: &str) -> Command {
    let mut c = Command::new(program);
    c.creation_flags(NO_WINDOW);
    c
}
pub fn show_in_folder(file: &Path) {
    let _ = Command::new("explorer.exe").raw_arg(format!("/select,\"{}\"", file.display())).spawn();
}
/// Whether Windows finds this program.
pub fn has(program: &str) -> bool {
    std::env::var_os("PATH").is_some_and(|p| std::env::split_paths(&p).any(|d| d.join(program).is_file()))
}
