// What the buttons do.
use crate::{text, win};
use serde_json::Value;
use slint::{ComponentHandle, Model, ModelRc, SharedString, StandardListViewItem, VecModel};
use std::{cell::{Cell, RefCell}, fs, future::Future, path::{Path, PathBuf}, process::{Child, Stdio}, rc::Rc, time::{Duration, Instant}};
use win::Buttons;

slint::include_modules!();

#[derive(Clone, Copy, PartialEq)]
enum Work { Listen, Make, Check }
/// What goes to make.ps1. Empty: left out.
#[derive(Default)]
struct Order { phrase: String, say: String, ignore: String, skip: String, mine: String }
struct Job { child: Child, work: Work, phrase: String, starting: &'static str, detail: String, since: Instant }

const LEVELS: [f64; 4] = [0.4, 0.5, 0.6, 0.7];
const CLIPS: [&str; 4] = ["1", "2", "3", "4"];       // times 4,300
const LEVEL_NAMES: [&str; 4] = ["very easily", "easily", "balanced", "strictly"];

pub struct App {
    pub ui: AppWindow,
    root: PathBuf,
    job: RefCell<Option<Job>>,
    listened: RefCell<String>,           // the phrase of the samples and the similar words
    samples: RefCell<Vec<PathBuf>>,
    words: Rc<VecModel<Word>>,
    names: RefCell<Vec<String>>,
    mine: RefCell<(String, Vec<PathBuf>)>,   // your own recordings, and the phrase they say
    timer: slint::Timer,
    /// A button is at work and may be asking something: the others wait.
    busy: Cell<bool>,
    /// The test answers the questions by itself.
    pub ask: RefCell<Option<Box<dyn Fn(&str) -> bool>>>,
}

/// The folder with make.ps1: the one of the program, or one above it (after `cargo build`).
pub fn find_root() -> Option<PathBuf> {
    std::env::current_exe().ok()?.ancestors().skip(1).find(|d| d.join("make.ps1").is_file()).map(Path::to_path_buf)
}
fn read(file: &Path) -> String { fs::read(file).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default() }

impl App {
    pub fn open(root: PathBuf) -> Result<Rc<App>, slint::PlatformError> {
        let app = Rc::new(App {
            ui: AppWindow::new()?, root, job: Default::default(), listened: Default::default(), samples: Default::default(),
            words: Default::default(), names: Default::default(), mine: Default::default(), timer: Default::default(),
            busy: Default::default(), ask: Default::default(),
        });
        let ui = &app.ui;
        ui.set_words(ModelRc::from(app.words.clone()));
        // The choice of voices is kept. Without an NVIDIA card Chatterbox starts off, because it would take hours.
        let kept = read(&app.root.join("data/voices.txt"));
        let on = |v: &str| if kept.trim().is_empty() { v != "Chatterbox" || win::has("nvidia-smi.exe") } else { kept.trim().split(", ").any(|k| k == v) };
        ui.set_piper(on("Piper"));
        ui.set_kokoro(on("Kokoro"));
        ui.set_chatterbox(on("Chatterbox"));
        // So are the number of clips and slow speech, like "3, slow".
        let kept = read(&app.root.join("data/clips.txt"));
        let mut kept = kept.trim().split(", ");
        if let Some(i) = kept.next().and_then(|n| CLIPS.iter().position(|c| *c == n)) { ui.set_clips(i as i32) }
        ui.set_slow(kept.next() == Some("slow"));

        macro_rules! on { ($set:ident, |$a:ident $(, $x:ident)*| $do:expr) => {{
            let weak = Rc::downgrade(&app);
            ui.$set(move |$($x),*| if let Some($a) = weak.upgrade() { $do })
        }} }
        on!(on_phrase_edited, |a| { a.show_listened(); a.show_mine() });
        on!(on_add_mine, |a| a.press(|a| async move { a.add_mine().await }));
        on!(on_forget_mine, |a| { a.mine.borrow_mut().1.clear(); a.show_mine() });
        on!(on_voices_changed, |a| { let _ = fs::create_dir_all(a.root.join("data")); let _ = fs::write(a.root.join("data/voices.txt"), a.voices()); });
        on!(on_clips_changed, |a| { let _ = fs::create_dir_all(a.root.join("data")); let _ = fs::write(a.root.join("data/clips.txt"), format!("{}{}", a.clips(), if a.ui.get_slow() { ", slow" } else { "" })); });
        on!(on_level_changed, |a| if a.ui.get_level() == 4 && a.ui.get_custom().is_empty() { a.ui.set_custom("0.6".into()) });
        on!(on_tick_all, |a, on| for i in 0..a.words.row_count() { let w = a.words.row_data(i).unwrap(); a.words.set_row_data(i, Word { on, ..w }) });
        on!(on_play, |a, i| if let Some(wav) = a.samples.borrow().get(i as usize) { win::play(wav) });
        on!(on_listen, |a| a.press(|a| async move { a.start(Work::Listen, a.boxes(), None).await }));
        on!(on_make, |a| a.press(|a| async move { a.start(Work::Make, a.boxes(), None).await }));
        on!(on_stop, |a| a.stop());
        on!(on_file_changed, |a| a.show_stats());
        on!(on_show_file, |a| if let Some(n) = a.file() { win::show_in_folder(&a.model(&n)) });
        on!(on_test, |a| a.press(|a| async move { a.test().await }));
        let weak = Rc::downgrade(&app);
        ui.window().on_close_requested(move || {
            let Some(a) = weak.upgrade() else { return slint::CloseRequestResponse::HideWindow };
            if a.busy.get() { return slint::CloseRequestResponse::KeepWindowShown }
            if a.job.borrow().is_none() { return slint::CloseRequestResponse::HideWindow }
            a.press(|a| async move {
                if a.asks("Wake Word Maker", "It's still working. Stop it?", Buttons::YesNo).await { a.stop(); let _ = a.ui.hide(); }
            });
            slint::CloseRequestResponse::KeepWindowShown
        });
        app.update_files(None);
        Ok(app)
    }
    pub fn run(self: Rc<Self>) -> Result<(), slint::PlatformError> { self.ui.run() }

    /// Does what a button is for, which can wait for an answer. One at a time.
    fn press<F: Future<Output = ()> + 'static>(self: &Rc<Self>, work: impl FnOnce(Rc<Self>) -> F) {
        if self.busy.replace(true) { return }
        let (a, work) = (self.clone(), work(self.clone()));
        if slint::spawn_local(async move { work.await; a.busy.set(false) }).is_err() { self.busy.set(false) }
    }
    async fn asks(&self, title: &str, text: &str, buttons: Buttons) -> bool {
        let answer = self.ask.borrow().as_ref().map(|ask| ask(text));
        match answer { Some(yes) => yes, None => win::ask_beside(self.ui.window(), title, text, buttons).await }
    }
    fn model(&self, name: &str) -> PathBuf { self.root.join("models").join(format!("{name}.onnx")) }
    fn voices(&self) -> String {
        let all = [("Piper", self.ui.get_piper()), ("Kokoro", self.ui.get_kokoro()), ("Chatterbox", self.ui.get_chatterbox())];
        all.iter().filter(|v| v.1).map(|v| v.0).collect::<Vec<_>>().join(", ")
    }
    fn clips(&self) -> &'static str { CLIPS.get(self.ui.get_clips() as usize).copied().unwrap_or("2") }
    fn say_result(&self, title: &str, text: &str) { self.ui.set_result_title(title.into()); self.ui.set_result_text(text.into()); }

    /// What is in the boxes: the phrase, how the voices say it, and what to ignore.
    fn boxes(&self) -> Order {
        let phrase = text::clean(&self.ui.get_phrase());
        let mut say = if self.is_listened(&phrase) { text::words(&self.ui.get_say()) } else { vec![] };
        let more = text::words(&self.ui.get_more());
        if !more.is_empty() && say.is_empty() { say.push(phrase.clone()) }      // -Say replaces the phrase, so it has to be in there too
        say.extend(more);
        Order { say: say.join(", "), ignore: text::words(&self.ui.get_ignore()).join(", "), skip: self.skip(&phrase), mine: self.my_files(&phrase).iter().map(|f| f.to_string_lossy()).collect::<Vec<_>>().join("|"), phrase }
    }
    fn is_listened(&self, phrase: &str) -> bool { !phrase.is_empty() && text::same(&self.listened.borrow(), phrase) }
    fn unticked(&self) -> Vec<String> { self.words.iter().filter(|w| !w.on).map(|w| w.text.into()).collect() }
    /// The similar words without a tick, if the list is for this phrase.
    fn skip(&self, phrase: &str) -> String {
        if !self.is_listened(phrase) { return String::new() }
        let off = self.unticked();
        if !off.is_empty() && off.len() == self.words.row_count() { "all".into() } else { off.join(", ") }
    }
    /// What Listen made belongs to one phrase: it hides while another one is typed.
    fn show_listened(&self) { self.ui.set_listened(self.is_listened(&text::clean(&self.ui.get_phrase()))) }

    /// Your recordings, if they are for this phrase.
    fn my_files(&self, phrase: &str) -> Vec<PathBuf> {
        let mine = self.mine.borrow();
        if !phrase.is_empty() && text::same(&mine.0, phrase) { mine.1.clone() } else { vec![] }
    }
    fn show_mine(&self) { self.ui.set_mine(self.my_files(&text::clean(&self.ui.get_phrase())).len() as i32) }
    async fn add_mine(&self) {
        let phrase = text::clean(&self.ui.get_phrase());
        if !text::has_letter(&phrase) { self.say_result("Type your wake word first", ""); self.ui.invoke_focus_phrase(); return }
        let files = win::pick_sounds(self.ui.window()).await;
        self.keep_mine(&phrase, files);
    }
    pub fn keep_mine(&self, phrase: &str, files: Vec<PathBuf>) {
        let mut all = self.my_files(phrase);
        all.extend(files.into_iter().filter(|f| !all.contains(f)).collect::<Vec<_>>());
        *self.mine.borrow_mut() = (phrase.into(), all);
        self.show_mine();
    }

    async fn start(self: &Rc<Self>, work: Work, order: Order, model: Option<&str>) {
        if self.job.borrow().is_some() { return }
        if !text::has_letter(&order.phrase) { self.say_result("Type your wake word first", ""); self.ui.invoke_focus_phrase(); return }
        let level = LEVELS.get(self.ui.get_level() as usize).copied().or_else(|| text::level(&self.ui.get_custom()));
        if work == Work::Make && level.is_none() {
            self.say_result("Check your own value", "It has to be a number from 0.1 to 0.9, for example 0.55.");
            self.ui.invoke_focus_custom();
            return;
        }
        let first = !self.root.join(".venv/Scripts/python.exe").exists();
        if first && !self.asks("One-time setup", "The first time, this downloads the free tools it needs (several GB) into this folder, and installs uv, a small free program, if you don't have it.\n\nContinue?", Buttons::OkCancel).await { return }
        if work != Work::Check && self.ui.get_chatterbox() && !self.root.join(".venv-chatterbox/ready.txt").exists()
            && !self.asks("Chatterbox voices", "Chatterbox needs a one-time download of about 10 GB. It goes into this folder and your user folder.\n\nContinue? To do without it, press Cancel and turn it off.", Buttons::OkCancel).await { return }
        if work == Work::Make {
            if !win::has("nvidia-smi.exe") && !self.asks("This will be slow", "This PC has no NVIDIA graphics card, so it would take many hours.\n\nMake it here anyway?", Buttons::YesNo).await { return }
            if self.model(&text::file_name(&order.phrase)).exists() && !self.asks("Wake Word Maker", &format!("You already made \"{}\". Replace it?", order.phrase), Buttons::YesNo).await { return }
        }
        // One command line for a hidden PowerShell: uv if it's missing, then make.ps1.
        let q = text::quote;
        let mut line = String::from("$ProgressPreference='SilentlyContinue'; ");
        let uv = std::env::var_os("LOCALAPPDATA").is_some_and(|d| Path::new(&d).join(r"Microsoft\WinGet\Links\uv.exe").exists());
        if !uv && !win::has("uv.exe") { line += "Write-Host 'Now: Installing uv, a small free program'; winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements | Out-Null; " }
        let what = match work { Work::Listen => "listen", Work::Make => "make", Work::Check => "check" };
        line += &format!("& {} {what} {}", q(&self.root.join("make.ps1").to_string_lossy()), q(&order.phrase));
        let mut add = |name: &str, value: &str| if !value.is_empty() { line += &format!(" -{name} {}", q(value)) };
        add("Say", &order.say);
        add("Ignore", &order.ignore);
        if work == Work::Make { add("Skip", &order.skip); add("Mine", &order.mine) }      // Listen shows all of them
        if work != Work::Check { add("Voices", &self.voices()) }
        if work == Work::Make { add("Sensitivity", &level.unwrap_or(0.6).to_string()); add("Clips", self.clips()) }
        if let Some(m) = model { add("Model", &self.model(m).to_string_lossy()); line += " -NoUpdate" }
        if work == Work::Make && self.ui.get_slow() { line += " -Pauses" }
        line += "; exit $LASTEXITCODE";
        let child = fs::create_dir_all(self.root.join("data")).and_then(|_| {
            win::hidden("powershell.exe").args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", &line])
                .env("PYTHONUNBUFFERED", "1").stdin(Stdio::null())
                .stdout(fs::File::create(self.log())?).stderr(fs::File::create(self.errors())?).spawn()
        });
        let child = match child { Ok(c) => c, Err(e) => { self.say_result("That didn't work", &e.to_string()); return } };
        let starting = if first { "Setting up (only the first time)..." } else { "Starting..." };
        *self.job.borrow_mut() = Some(Job { child, work, phrase: order.phrase, starting, detail: String::new(), since: Instant::now() });
        self.ui.set_working(true);
        self.ui.set_progress(-1.0);
        self.ui.set_step(starting.into());
        self.ui.set_detail("".into());
        self.say_result("", "");
        win::stay_awake(true);
        let weak = Rc::downgrade(self);
        self.timer.start(slint::TimerMode::Repeated, Duration::from_millis(500), move || if let Some(a) = weak.upgrade() { a.look() });
    }
    fn log(&self) -> PathBuf { self.root.join("data/app.log") }
    fn errors(&self) -> PathBuf { self.root.join("data/app.log.err") }

    fn look(&self) {
        let done = match self.job.borrow_mut().as_mut() { Some(j) => j.child.try_wait().ok().flatten(), None => return };
        if let Some(code) = done { self.complete(code.success()); return }
        let Some(p) = text::progress(&read(&self.log())) else { return };
        let mut job = self.job.borrow_mut();
        let Some(job) = job.as_mut() else { return };
        if job.detail != p.detail { job.detail = p.detail.clone(); job.since = Instant::now() }
        // Nothing counts up in such a step, so the time shows that it's still busy.
        let time = job.since.elapsed().as_secs();
        let detail = if p.now && time >= 5 { format!("{} ({}:{:02})", p.detail, time / 60, time % 60) } else { p.detail };
        self.ui.set_step(if p.step.is_empty() { job.starting.into() } else { p.step.into() });
        self.ui.set_detail(detail.into());
        self.ui.set_progress(p.part);
    }
    fn end(&self) -> Option<Job> {
        self.timer.stop();
        win::stay_awake(false);
        self.ui.set_working(false);
        self.job.borrow_mut().take()
    }
    /// Only this window's own work: the hidden PowerShell and what it started.
    fn stop(&self) {
        if let Some(mut job) = self.end() {
            let _ = win::hidden("taskkill.exe").args(["/T", "/F", "/PID", &job.child.id().to_string()]).stdout(Stdio::null()).stderr(Stdio::null()).status();
            let _ = job.child.wait();
            self.say_result("Stopped", "");
        }
    }
    fn complete(&self, ok: bool) {
        let Some(job) = self.end() else { return };
        let out = read(&self.log());
        match job.work {
            Work::Listen if ok => if let Some(folder) = text::after(&out, "samples in ") { return self.show_samples(&job.phrase, Path::new(folder), &out) },
            Work::Make if ok => if let Some((_, file)) = text::after(&out, "Trained in ").and_then(|l| l.split_once(": ")) {
                let file = Path::new(file);
                self.update_files(file.file_stem().map(|n| n.to_string_lossy().into_owned()));
                self.ui.set_page(1);
                self.say_result(&format!("Done: {}", file.file_name().unwrap_or_default().to_string_lossy()), "Now try it with your own voice.");
                win::call_attention(self.ui.window());
                return;
            },
            Work::Check if ok => return self.show_stats(),
            _ => {}
        }
        let why = text::reason(&out, &read(&self.errors())).unwrap_or("Check your internet connection and try again.".into());
        self.say_result("That didn't work", &format!("{why}\nDetails: data\\app.log and data\\app.log.err"));
    }
    fn show_samples(&self, phrase: &str, folder: &Path, out: &str) {
        let mut wavs: Vec<PathBuf> = fs::read_dir(folder).into_iter().flatten().flatten().map(|f| f.path()).filter(|p| p.extension().is_some_and(|e| e == "wav")).collect();
        wavs.sort();
        self.ui.set_samples(wavs.len() as i32);
        *self.samples.borrow_mut() = wavs;
        let same = self.is_listened(phrase);
        let off = if same { self.unticked() } else { vec![] };       // keeps what was unticked for this phrase
        if !same { self.ui.set_say("".into()) }                      // that spelling was for another phrase
        let found = text::after(out, "Similar words: ").unwrap_or("");
        self.words.set_vec(found.split(", ").filter(|w| !w.is_empty()).map(|w| Word { text: w.into(), on: !off.iter().any(|o| o == w) }).collect::<Vec<_>>());
        *self.listened.borrow_mut() = phrase.into();
        self.show_listened();
        self.say_result("Press the numbers to hear it", "Sounds right? Then press Make it.");
    }

    fn file(&self) -> Option<String> { self.names.borrow().get(usize::try_from(self.ui.get_file()).ok()?).cloned() }
    /// Fills the list with the files in models, newest first, and picks `pick` (or keeps what was picked).
    fn update_files(&self, pick: Option<String>) {
        let pick = pick.or_else(|| self.file());
        let mut found: Vec<_> = fs::read_dir(self.root.join("models")).into_iter().flatten().flatten()
            .filter(|f| f.path().extension().is_some_and(|e| e == "onnx"))
            .filter_map(|f| Some((f.metadata().ok()?.modified().ok()?, f.path().file_stem()?.to_string_lossy().into_owned()))).collect();
        found.sort_by(|a, b| b.cmp(a));
        let names: Vec<String> = found.into_iter().map(|f| f.1).collect();
        let at = names.iter().position(|n| Some(n) == pick.as_ref()).unwrap_or(0);
        self.ui.set_files(ModelRc::new(VecModel::from_iter(names.iter().map(|n| StandardListViewItem::from(SharedString::from(n))))));
        self.ui.set_file(if names.is_empty() { -1 } else { at as i32 });
        *self.names.borrow_mut() = names;
        self.show_stats();
    }
    /// The results maker.py saved next to a model.
    fn results(&self, name: &str) -> Value { serde_json::from_str(read(&self.model(name).with_extension("json")).trim_start_matches('\u{feff}')).unwrap_or_default() }
    fn show_stats(&self) {
        let name = self.file().unwrap_or_default();
        let r = self.results(&name);
        let tested = r["results"].is_object();
        self.ui.set_file_name(name.into());
        self.ui.set_tested(tested);
        let kinds = [("the wake word", "Heard your wake word"), ("words that sound like it", "Woke up to similar words"), ("everyday sentences", "Woke up to normal talk"), ("your own voice", "Heard your own voice")];
        let of = |n: &Value| format!("{} of {}", n[0], n[1]);
        let scores = kinds.iter().filter(|k| r["results"][k.0].is_object())
            .map(|k| Score { what: k.1.into(), quiet: of(&r["results"][k.0]["quiet"]).into(), noisy: of(&r["results"][k.0]["noisy"]).into() });
        self.ui.set_scores(ModelRc::new(VecModel::from_iter(scores)));
        if !tested { self.ui.set_stats("Not tested yet.".into()); return }
        let s = |k: &str| r[k].as_str().unwrap_or("").to_string();
        let mut text = format!("Wake word: {}", if s("say").is_empty() { s("phrase") } else { s("say") });
        if let Some(n) = r["sensitivity"].as_f64() {
            let name = LEVELS.iter().position(|l| (l - n).abs() < 0.0001).map_or("custom", |i| LEVEL_NAMES[i]);
            text += &format!("\nWakes up: {name} ({n})");
        }
        if !s("voices").is_empty() {
            let voices: Vec<String> = s("voices").split(", ").map(|v| v[..1].to_uppercase() + &v[1..]).collect();
            text += &format!("\nVoices: {}", voices.join(", "));
        }
        if let Some(n) = r["clips"].as_f64() {
            text += &format!("\nVoice clips: {}{}", text::thousands((n * 4300.0).round() as f32), if r["pauses"] == true { ", also said slowly" } else { "" });
        }
        let mine = r["mine"].as_i64().filter(|n| *n > 0);
        if let Some(n) = mine { text += &format!("\nYour recordings: {n} used") }
        self.ui.set_stats(format!("{text}\nTested on {} with computer voices it never heard{}.", s("tested"), if mine.is_some() { ", and recordings of you that it didn't learn from" } else { "" }).into());
    }
    async fn test(self: &Rc<Self>) {
        let Some(name) = self.file() else { return };
        if !self.model(&name).exists() { return self.update_files(None) }
        let r = self.results(&name);
        let s = |k: &str| r[k].as_str().unwrap_or("").to_string();
        let mut order = Order { phrase: s("phrase"), say: s("say"), ignore: s("ignore"), ..Default::default() };
        // A file without saved words (made before they were saved, or somewhere else): are the ones in the boxes right?
        if order.phrase.is_empty() {
            order = self.boxes();
            if !text::has_letter(&order.phrase) { order = Order { phrase: text::clean(&name.replace('_', " ")), ..Default::default() } }
            let ways = if order.say.is_empty() { &order.phrase } else { &order.say };
            if !self.asks("Test it", &format!("Which words wake up \"{name}\"? It will be tested with:\n\n{ways}\n\nNot right? Press Cancel, type them on the Make page, then test again."), Buttons::OkCancel).await { return }
        }
        self.start(Work::Check, order, Some(&name)).await;
    }
}
