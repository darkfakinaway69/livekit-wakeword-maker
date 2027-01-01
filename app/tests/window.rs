// Opens the real window with a stand-in for make.ps1, presses the buttons and checks what they do. Nothing is trained.
//   cargo test                         with pictures: set SHOTS to a folder
#![allow(dead_code)]
#[path = "../src/app.rs"]
mod app;
#[path = "../src/text.rs"]
mod text;
#[path = "../src/win.rs"]
mod win;

use slint::{ComponentHandle, Model, platform::{PointerEventButton, WindowEvent}};
use std::{cell::RefCell, fs, path::Path, rc::Rc, time::{Duration, Instant}};

const MAKE: &str = r#"param([Parameter(Position=0)]$Command,[Parameter(Position=1)]$Phrase,$Say="",$Ignore="",$Skip="",$Voices="",$Sensitivity="",$Clips="",[switch]$Pauses,$Model="",$Mine="",[switch]$NoUpdate)
Set-Content -Encoding utf8 "$PSScriptRoot\call.txt" "$Command|$Phrase|say=$Say|ignore=$Ignore|skip=$Skip|voices=$Voices|level=$Sensitivity|clips=$Clips$(if($Pauses){" slow"})|model=$(if($Model){Split-Path $Model -Leaf})|$NoUpdate$(if($Mine){"|mine=$Mine"})"
if ($Phrase -eq "break it") { Write-Host "error: This is a test error."; exit 1 }
if ($Phrase -eq "hey slow") { Start-Sleep 60 }
if ($Phrase -eq "hey wait") { Write-Host "Training on: a card"; Write-Host "Waiting: only 1.2 GB of memory is free and it needs 11. Close other programs (games, emulators, browsers)."; Start-Sleep 3; Write-Host "Now: Starting Chatterbox"; Start-Sleep 60 }
if ($Command -eq "listen") { Write-Host "6 samples in $PSScriptRoot\data\it's a preview"; Write-Host "Play them."; Write-Host "Similar words: $(if($Phrase -eq 'hey robot'){'hey robert, hey rabbit, hey robust, hey roast, hey roma, hey rotate, hey reboot, hey hobart, hey robes, hey rebate, hey probate, hey robo, hey rollout, hey reebok, hey roped, hey rojas, hey crowbar, hey roebuck, hey rebut, hey rebar, hey croat, hey'}else{'hey marvel, hey marcus'})" }
if ($Command -eq "make") { Write-Host "  train standard: 3000/5000"; Start-Sleep 2; $n=$Phrase -replace ' ','_'; Copy-Item "$PSScriptRoot\s.json" "$PSScriptRoot\models\$n.json"; Set-Content "$PSScriptRoot\models\$n.onnx" x; Write-Host "Trained in 1.0 min: $PSScriptRoot\models\$n.onnx" }
exit 0
"#;
const RESULTS: &str = r#"{"phrase":"hey robot","say":"hey robot, robot, okay robot","ignore":"hey roger","sensitivity":0.6,"voices":"piper, kokoro, chatterbox","clips":3,"pauses":true,"tested":"2026-12-27 13:24","results":{"the wake word":{"quiet":[47,48],"noisy":[48,48]},"words that sound like it":{"quiet":[15,192],"noisy":[21,192]},"everyday sentences":{"quiet":[0,160],"noisy":[0,160]}}}"#;

fn check(what: &str, got: impl AsRef<str>, want: &str) {
    if got.as_ref() == want { println!("ok   {what}"); return }
    println!("FAIL {what}\n     got  {}\n     want {want}", got.as_ref());
    std::process::exit(1);
}

struct Test { app: Rc<app::App>, root: std::path::PathBuf, asked: Rc<RefCell<Vec<String>>> }
impl Test {
    fn call(&self) -> String { fs::read_to_string(self.root.join("call.txt")).unwrap_or_default().trim_matches(['\u{feff}', '\r', '\n']).to_string() }
    fn shot(&self, name: &str) {
        let Ok(dir) = std::env::var("SHOTS") else { return };
        let p = self.app.ui.window().take_snapshot().unwrap();
        let mut out = format!("P6 {} {} 255\n", p.width(), p.height()).into_bytes();
        for c in p.as_slice() { out.extend([c.r, c.g, c.b]) }
        fs::write(Path::new(&dir).join(format!("{name}.ppm")), out).unwrap();
    }
    fn click(&self, x: f32, y: f32) {
        let position = slint::LogicalPosition::new(x, y);
        for e in [WindowEvent::PointerMoved { position }, WindowEvent::PointerPressed { position, button: PointerEventButton::Left }, WindowEvent::PointerReleased { position, button: PointerEventButton::Left }] { self.app.ui.window().dispatch_event(e) }
    }
    fn key(&self, text: impl Into<slint::SharedString>) {
        let text = text.into();
        self.app.ui.window().dispatch_event(WindowEvent::KeyPressed { text: text.clone() });
        self.app.ui.window().dispatch_event(WindowEvent::KeyReleased { text });
    }
}
async fn wait(ms: u64) { let (tx, rx) = std::sync::mpsc::channel(); slint::Timer::single_shot(Duration::from_millis(ms), move || { let _ = tx.send(()); }); std::future::poll_fn(move |cx| if rx.try_recv().is_ok() { std::task::Poll::Ready(()) } else { let w = cx.waker().clone(); slint::Timer::single_shot(Duration::from_millis(20), move || w.wake()); std::task::Poll::Pending }).await }
async fn finish(t: &Test) { wait(100).await; let from = Instant::now(); while t.app.ui.get_working() { assert!(from.elapsed().as_secs() < 30, "it never ended"); wait(100).await } wait(100).await }

/// Waits for this program's own Windows box, answers it and says what was seen. A box that never shows up locks the window.
fn answer(id: i32) -> std::thread::JoinHandle<String> {
    std::thread::spawn(move || {
        use windows_sys::Win32::UI::WindowsAndMessaging::*;
        let class: Vec<u16> = "#32770\0".encode_utf16().collect();
        let null = std::ptr::null_mut();
        let from = Instant::now();
        let (mut found, mut seen) = (false, false);
        while from.elapsed().as_secs() < 5 && !seen {
            std::thread::sleep(Duration::from_millis(50));
            let mut h = null;
            loop {
                h = unsafe { FindWindowExW(null, h, class.as_ptr(), std::ptr::null()) };
                if h.is_null() { break }
                let mut pid = 0;
                unsafe { GetWindowThreadProcessId(h, &mut pid) };
                if pid != std::process::id() { continue }
                found = true;
                seen = unsafe { IsWindowVisible(h) } != 0;
                if seen || from.elapsed().as_secs() >= 4 { unsafe { PostMessageW(h, WM_COMMAND, id as usize, 0) }; break }
            }
            if found && from.elapsed().as_secs() >= 4 { break }
        }
        format!("found {found}, visible {seen}")
    })
}

async fn steps(t: Test) {
    let ui = &t.app.ui;
    wait(300).await;
    t.shot("1start");
    check("no files yet", ui.get_files().row_count().to_string(), "0");
    ui.invoke_make(); wait(100).await;
    check("asks for a phrase", ui.get_result_title(), "Type your wake word first");
    for c in "Hey  robot!".chars() { t.key(c) }          // the box has the focus
    check("typing", ui.get_phrase(), "Hey  robot!");
    ui.set_phrase("hey robot".into()); ui.set_more("robot, okay robot".into()); ui.set_ignore("hey roger, hey robin".into());
    ui.invoke_listen(); wait(100).await;
    check("working", ui.get_working().to_string(), "true");
    finish(&t).await;
    check("listen", t.call(), "listen|hey robot|say=hey robot, robot, okay robot|ignore=hey roger, hey robin|skip=|voices=Piper, Kokoro, Chatterbox|level=|clips=|model=|False");
    check("samples and words", format!("{} {} {}", ui.get_samples(), ui.get_words().row_count(), ui.get_listened()), "6 22 true");
    t.shot("app");
    ui.invoke_play(0);
    let words = ui.get_words();
    let on = |i: usize| words.row_data(i).unwrap().on;
    t.click(565.0, 187.0);                                 // the tick of the second word
    check("a click unticks", format!("{} {}", on(0), on(1)), "true false");
    ui.invoke_tick_all(true);
    check("tick all, after a click", on(1).to_string(), "true");
    ui.invoke_tick_all(false);
    ui.invoke_tick_all(true);
    t.click(565.0, 187.0);
    ui.set_say("hey roe bot".into());
    ui.set_phrase("hey jarvis".into()); ui.invoke_phrase_edited();
    check("another phrase hides it", ui.get_listened().to_string(), "false");
    ui.set_phrase("Hey robot".into()); ui.invoke_phrase_edited();
    check("and back", ui.get_listened().to_string(), "true");
    ui.set_phrase("hey robot".into()); ui.invoke_listen(); finish(&t).await;
    check("listen again keeps the tick and the spelling", format!("{} {} {}", on(0), on(1), ui.get_say()), "true false hey roe bot");
    ui.set_level(4); ui.invoke_level_changed(); ui.set_custom("5".into()); ui.invoke_make(); wait(100).await;
    check("own value too high", ui.get_result_title(), "Check your own value");
    ui.set_custom("0,55".into());
    ui.set_chatterbox(false); ui.invoke_voices_changed();
    ui.set_clips(2); ui.set_slow(true); ui.invoke_clips_changed();
    t.app.keep_mine("hey robot", vec!["C:\\my voice\\a (1).m4a".into(), "C:\\my voice\\it's me.m4a".into()]);
    t.app.keep_mine("hey robot", vec!["C:\\my voice\\a (1).m4a".into()]);
    check("own recordings, each once", ui.get_mine().to_string(), "2");
    ui.set_phrase("hey rob".into()); ui.invoke_phrase_edited();
    check("they belong to their phrase", ui.get_mine().to_string(), "0");
    ui.set_phrase("hey robot".into()); ui.invoke_phrase_edited();
    let w = |s: &str| s.encode_utf16().collect::<Vec<u16>>();
    check("one picked", format!("{:?}", win::picked(&w("C:\\a\\b c.m4a\0\0"))), "[\"C:\\\\a\\\\b c.m4a\"]");
    check("more picked", format!("{:?}", win::picked(&w("C:\\a\0b c.m4a\0d.wav\0\0"))), "[\"C:\\\\a\\\\b c.m4a\", \"C:\\\\a\\\\d.wav\"]");
    t.shot("2mine");
    ui.invoke_make(); wait(1600).await;
    check("progress", format!("{} / {}", ui.get_step(), ui.get_detail()), "Training: 60% / 3,000 of 5,000 steps");
    t.shot("3working");
    finish(&t).await;
    check("make", t.call(), "make|hey robot|say=hey roe bot, robot, okay robot|ignore=hey roger, hey robin|skip=hey rabbit|voices=Piper, Kokoro|level=0.55|clips=3 slow|model=|False|mine=C:\\my voice\\a (1).m4a|C:\\my voice\\it's me.m4a");
    check("done", format!("{} {} {}", ui.get_page(), ui.get_file_name(), ui.get_result_title()), "1 hey_robot Done: hey_robot.onnx");
    check("scores", ui.get_scores().iter().map(|s| format!("{} {}", s.quiet, s.noisy)).collect::<Vec<_>>().join(", "), "47 of 48 48 of 48, 15 of 192 21 of 192, 0 of 160 0 of 160");
    check("stats", ui.get_stats(), "Wake word: hey robot, robot, okay robot\nWakes up: balanced (0.6)\nVoices: Piper, Kokoro, Chatterbox\nVoice clips: 12,900, also said slowly\nTested on 2026-12-27 13:24 with computer voices it never heard.");
    ui.invoke_test(); finish(&t).await;
    check("test", t.call(), "check|hey robot|say=hey robot, robot, okay robot|ignore=hey roger|skip=|voices=|level=|clips=|model=hey_robot.onnx|True");
    fs::write(t.root.join("models/hey_computer.onnx"), "x").unwrap();
    t.asked.borrow_mut().clear();
    ui.set_page(0); ui.invoke_make(); wait(300).await;
    check("asks before replacing", t.asked.borrow().join("|"), "You already made \"hey robot\". Replace it?");
    finish(&t).await;
    ui.set_file(1); ui.invoke_file_changed();
    check("picking a file", format!("{} {}", ui.get_file_name(), ui.get_stats()), "hey_computer Not tested yet.");
    ui.invoke_test(); finish(&t).await;
    check("test without saved words uses the boxes", t.call().chars().take(16).collect::<String>(), "check|hey robot|");
    ui.set_file(0); ui.invoke_file_changed(); ui.invoke_test(); finish(&t).await; t.shot("results");
    ui.set_page(0); ui.set_phrase("break it".into()); ui.invoke_listen(); finish(&t).await;
    check("an error", format!("{}: {}", ui.get_result_title(), ui.get_result_text()), "That didn't work: This is a test error.\nDetails: data\\app.log and data\\app.log.err");
    t.shot("4error");
    ui.set_phrase("hey jarvis".into()); ui.invoke_listen(); finish(&t).await;
    check("a new phrase starts clean", format!("[{}] {}", ui.get_say(), words.row_count()), "[] 2");
    ui.invoke_tick_all(false); ui.set_level(3); ui.set_clips(1); ui.set_slow(false); ui.set_more("".into()); ui.invoke_make(); finish(&t).await;
    check("nothing ticked", t.call(), "make|hey jarvis|say=|ignore=hey roger, hey robin|skip=all|voices=Piper, Kokoro|level=0.7|clips=2|model=|False");
    ui.set_page(0); ui.set_phrase("hey slow".into()); ui.invoke_make(); wait(1500).await;
    ui.invoke_stop();
    check("stop", format!("{} {}", ui.get_working(), ui.get_result_title()), "false Stopped");
    ui.set_phrase("hey wait".into()); ui.invoke_make(); wait(2500).await;
    check("waiting for memory", format!("{} / {} {}", ui.get_step(), ui.get_detail(), ui.get_progress()), "Waiting for memory: 11 GB has to be free / Close games, emulators and browsers. -1");
    t.shot("7waiting");
    wait(3000).await;
    check("going on after the wait", format!("{} / {}", ui.get_step(), ui.get_detail()), "Starting... / Starting Chatterbox");
    wait(5000).await;
    check("the time, when it takes long", (ui.get_detail().starts_with("Starting Chatterbox (0:0") && ui.get_progress() < 0.0).to_string(), "true");
    t.shot("8starting");
    ui.invoke_stop();
    ui.set_phrase("it's hey-day \u{e9}\u{2019}; $x".into()); ui.invoke_listen(); finish(&t).await;
    check("odd characters", t.call().split('|').nth(1).unwrap_or(""), "it's hey-day \u{e9} x");
    let again = app::App::open(t.root.clone()).unwrap();
    check("the voices are kept", format!("{} {} {}", again.ui.get_piper(), again.ui.get_kokoro(), again.ui.get_chatterbox()), "true true false");
    check("the clips are kept", format!("{} {}", again.ui.get_clips(), again.ui.get_slow()), "2 true");
    // The real box, not the stand-in: it has to show up while its window is open.
    again.ui.window().set_position(slint::LogicalPosition::new(-4000.0, 0.0));
    again.ui.show().unwrap(); wait(500).await;
    again.ui.set_phrase("hey robot".into());
    let _ = fs::remove_file(t.root.join("call.txt"));
    let no = answer(windows_sys::Win32::UI::WindowsAndMessaging::IDNO);
    again.ui.invoke_make();
    while !no.is_finished() { wait(100).await }
    check("the real box shows up", no.join().unwrap(), "found true, visible true");
    wait(300).await;
    check("No leaves the file alone", format!("{}{}", again.ui.get_working(), t.call()), "false");
    let yes = answer(windows_sys::Win32::UI::WindowsAndMessaging::IDYES);
    again.ui.invoke_make(); again.ui.invoke_make();        // a second press while it asks does nothing
    while !yes.is_finished() { wait(100).await }
    check("the box shows up again", yes.join().unwrap(), "found true, visible true");
    wait(300).await;
    check("Yes starts it", again.ui.get_working().to_string(), "true");
    while again.ui.get_working() { wait(100).await }
    let pick = answer(windows_sys::Win32::UI::WindowsAndMessaging::IDCANCEL);
    again.ui.invoke_add_mine();
    while !pick.is_finished() { wait(100).await }
    check("the box to pick recordings shows up", pick.join().unwrap(), "found true, visible true");
    wait(300).await;
    check("Cancel adds nothing", again.ui.get_mine().to_string(), "0");
    // Closing the window while it works.
    again.ui.set_phrase("hey slow".into()); again.ui.invoke_listen(); wait(1000).await;
    for (id, open) in [(windows_sys::Win32::UI::WindowsAndMessaging::IDNO, true), (windows_sys::Win32::UI::WindowsAndMessaging::IDYES, false)] {
        let close = answer(id);
        again.ui.window().dispatch_event(WindowEvent::CloseRequested);
        while !close.is_finished() { wait(100).await }
        check("closing asks", close.join().unwrap(), "found true, visible true");
        wait(1500).await;
        check("and does what was answered", format!("{} {}", again.ui.window().is_visible(), again.ui.get_working()), &format!("{open} {open}"));
    }
    ui.set_phrase("hey robot".into()); ui.invoke_listen(); finish(&t).await;
    ui.window().set_size(slint::LogicalSize::new(760.0, 480.0)); wait(300).await; t.shot("5small");
    ui.window().set_size(slint::LogicalSize::new(840.0, 560.0)); ui.global::<app::Palette>().set_color_scheme(slint::language::ColorScheme::Dark); wait(300).await; t.shot("6dark");
    println!("all passed");
    let _ = fs::remove_dir_all(&t.root);
    slint::quit_event_loop().unwrap();
}

fn main() {
    assert_eq!(text::clean("  Hey,  robot! "), "Hey robot");
    assert_eq!(text::level("0.95"), None);
    assert_eq!(text::level("1e-1"), None);
    assert_eq!(text::quote("it's \u{2019}"), "'it''s \u{2019}\u{2019}'");
    assert_eq!(text::progress("  tts piper: 5/10\n  the wake word, quiet: woke up 4/5 times").unwrap().step, "Making the voices: 50%");
    let wait = "Voices ready\n  tts piper: 5/10\nWaiting: only 1.2 GB of memory is free and it needs 9. Close other programs.\r\n";
    assert!(text::progress(wait).unwrap().step.starts_with("Waiting for memory: 9 GB"));
    assert_eq!(text::progress(&format!("{wait}  train standard: 1/2")).unwrap().step, "Training: 50%");
    assert_eq!(text::progress("Training on: a card"), None);
    let shown = |out: &str| { let p = text::progress(out).unwrap(); format!("{} / {} {:.2} {}", p.step, p.detail, p.part, p.now) };
    assert_eq!(shown("Now: Checking\r\nNow: Loading\r\n"), " / Loading -1.00 true");
    assert_eq!(shown("Now: Loading\n  natural tts: 583/8600"), "Making the voices: 7% / 583 of 8,600 clips 0.16 false");
    assert_eq!(shown("  natural tts: 4300/8600\nChatterbox: full. Starting it again...\nNow: Starting Chatterbox"), "Making the voices: 50% / Starting Chatterbox 0.20 true");
    assert_eq!(shown("  natural mix train: 9/9\n  natural real speech train: ..."), "Adding noise and rooms... /  0.30 false");
    assert_eq!(shown("  export: ...\nNow: Saving the file\n\nTrained in 1.0 min: x\n  check: 40/1000"), "Checking how well it works / 40 of 1,000 clips 0.97 false");
    assert_eq!(shown("  train standard: 5000/5000\nTrained in 1.0 min: x"), "Checking how well it works /  0.97 false");
    let root = std::env::temp_dir().join(format!("wake word test's {}", std::process::id()));
    for d in [".venv/Scripts", ".venv-chatterbox", "models", "data/it's a preview"] { fs::create_dir_all(root.join(d)).unwrap() }
    for i in 1..7 { fs::write(root.join(format!("data/it's a preview/0{i}.wav")), "").unwrap() }
    for (f, s) in [("make.ps1", MAKE), ("s.json", RESULTS), (".venv/Scripts/python.exe", ""), (".venv-chatterbox/ready.txt", "")] { fs::write(root.join(f), s).unwrap() }
    fs::write(root.join("data/voices.txt"), "Piper, Kokoro, Chatterbox\r\n").unwrap();
    let app = app::App::open(root.clone()).unwrap();
    let asked = Rc::new(RefCell::new(vec![]));
    let keep = asked.clone();
    *app.ask.borrow_mut() = Some(Box::new(move |text| { keep.borrow_mut().push(text.to_string()); true }));
    app.ui.window().set_position(slint::LogicalPosition::new(-4000.0, 0.0));
    app.ui.show().unwrap();
    slint::spawn_local(steps(Test { app, root, asked })).unwrap();
    slint::run_event_loop_until_quit().unwrap();
}
