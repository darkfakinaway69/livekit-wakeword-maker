// The few things that only Windows itself can do.
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{ffi::c_void, future::{Future, poll_fn}, os::windows::process::CommandExt, path::Path, process::Command, sync::mpsc, task::Poll, thread};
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
/// A question in Windows' own box, before there is a window. True for OK and Yes.
pub fn ask(title: &str, text: &str, buttons: Buttons) -> bool { message_box(std::ptr::null_mut(), title, text, buttons) }
/// The same for an open window. The box gets its own thread: inside one of the window's own events,
/// the window would paint itself without end and the box would never show up.
pub fn ask_beside(window: &slint::Window, title: &str, text: &str, buttons: Buttons) -> impl Future<Output = bool> + use<> {
    let mut question = Some((handle(Some(window)) as usize, title.to_string(), text.to_string()));
    let (tx, rx) = mpsc::channel();
    poll_fn(move |cx| {
        if let Some((owner, title, text)) = question.take() {
            let (tx, waker) = (tx.clone(), cx.waker().clone());
            thread::spawn(move || { let _ = tx.send(message_box(owner as *mut c_void, &title, &text, buttons)); waker.wake(); });
        }
        rx.try_recv().map_or(Poll::Pending, Poll::Ready)
    })
}
fn message_box(owner: *mut c_void, title: &str, text: &str, buttons: Buttons) -> bool {
    let kind = match buttons { Buttons::Ok => MB_OK, Buttons::OkCancel => MB_OKCANCEL, Buttons::YesNo => MB_YESNO };
    let answer = unsafe { MessageBoxW(owner, wide(text).as_ptr(), wide(title).as_ptr(), kind | MB_TASKMODAL) };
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
