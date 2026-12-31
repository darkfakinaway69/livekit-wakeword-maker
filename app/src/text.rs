// What is typed in the boxes, and what make.ps1 prints.

/// Only letters, digits, ' and -, with single spaces.
pub fn clean(text: &str) -> String {
    let kept: String = text.chars().map(|c| if c.is_alphanumeric() || c == '\'' || c == '-' { c } else { ' ' }).collect();
    kept.split_whitespace().collect::<Vec<_>>().join(" ").trim_matches([' ', '-']).to_string()
}
pub fn has_letter(text: &str) -> bool { text.chars().any(char::is_alphabetic) }
/// Words with commas between them, without the empty ones.
pub fn words(text: &str) -> Vec<String> { text.split(',').map(clean).filter(|w| has_letter(w)).collect() }
pub fn same(a: &str, b: &str) -> bool { a.to_lowercase() == b.to_lowercase() }

/// The name make.ps1 gives the file: "Hey robot!" becomes hey_robot.
pub fn file_name(phrase: &str) -> String {
    let kept: String = phrase.to_lowercase().chars().map(|c| if c.is_alphanumeric() { c } else { ' ' }).collect();
    kept.split_whitespace().collect::<Vec<_>>().join("_")
}
/// A number from 0.1 to 0.9. "0,55" is fine too.
pub fn level(text: &str) -> Option<f64> {
    let t = text.trim().replace(',', ".");
    if !t.chars().all(|c| c.is_ascii_digit() || c == '.') { return None }
    t.parse().ok().filter(|n| (0.1..=0.9).contains(n))
}
/// For a PowerShell command line. PowerShell takes the curly ones for quotes too.
pub fn quote(text: &str) -> String {
    let mut out = String::from("'");
    for c in text.chars() {
        if matches!(c, '\'' | '\u{2018}'..='\u{201B}') { out.push(c) }
        out.push(c);
    }
    out + "'"
}

/// The steps of make.ps1's output, and where each one starts and ends on the bar.
/// The last word: what it counts.
const STEPS: [(&str, &str, f32, f32, &str); 8] = [
    ("download", "Downloading sounds (only the first time)", 0.0, 0.15, "collections"), (" tts", "Making the voices", 0.15, 0.25, "clips"),
    (" mix ", "Adding noise and rooms", 0.25, 0.30, "clips"), ("real speech", "Adding noise and rooms", 0.30, 0.30, ""),
    ("train standard", "Training", 0.30, 0.95, "steps"),
    ("calibrate", "Finishing", 0.95, 0.97, ""), ("export", "Finishing", 0.95, 0.97, ""), (" check ", "Testing", 0.0, 1.0, "clips")];

#[derive(Debug, Default, PartialEq)]
pub struct Progress {
    /// Empty: no step yet, it's still starting.
    pub step: String,
    /// The line below it: "3,000 of 5,000 steps", or what it's busy with.
    pub detail: String,
    /// How far the bar is. Below 0: not known.
    pub part: f32,
    /// The detail is from a "Now: " line, so nothing counts up while it's busy.
    pub now: bool,
}
/// 8600 becomes 8,600.
pub fn thousands(n: f32) -> String {
    let digits = format!("{n:.0}");
    digits.char_indices().flat_map(|(i, c)| (i > 0 && (digits.len() - i) % 3 == 0).then_some(',').into_iter().chain([c])).collect()
}

/// What to show for the last lines of the output, like "  train standard: 3000/5000" and "Now: Loading the clips".
pub fn progress(output: &str) -> Option<Progress> {
    // maker.py says this once, and prints something else when it goes on.
    let waiting = output.lines().rfind(|l| !l.trim().is_empty()).and_then(|l| l.strip_prefix("Waiting: ")?.split_once("it needs ")?.1.split_once('.'));
    if let Some((need, _)) = waiting {
        return Some(Progress { step: format!("Waiting for memory: {need} GB has to be free"), detail: "Close games, emulators and browsers.".into(), part: -1.0, now: false })
    }
    // From the end: the last step, and what it said it's busy with since then.
    let mut now = None;
    let last = output.lines().rev().find_map(|l| {
        if now.is_none() { now = l.strip_prefix("Now: ").map(|t| t.trim().to_string()) }
        let (stage, rest) = l.strip_prefix("  ")?.split_once(": ")?;
        if !stage.chars().all(|c| c.is_alphanumeric() || c == '_' || c == ' ') { return None }
        let stage = format!(" {stage} ");
        let step = STEPS.iter().find(|s| stage.contains(s.0))?;
        if rest.starts_with("...") { return Some((step, 0.0, 0.0)) }
        let (done, all) = rest.split_once('/')?;
        Some((step, done.parse::<f32>().ok()?, all.trim_end().parse::<f32>().ok()?))
    });
    let busy = now.is_some();
    let Some((&(key, name, from, to, unit), done, all)) = last else {
        return (busy || output.contains("\nWaiting: ")).then(|| Progress { detail: now.unwrap_or_default(), part: -1.0, now: busy, ..Default::default() })
    };
    let part = if all > 0.0 { (done / all).min(1.0) } else { 0.0 };
    let detail = now.unwrap_or_else(|| if all > 0.0 { format!("{} of {} {unit}", thousands(done), thousands(all)) } else { String::new() });
    if output.contains("Trained in") {      // the test after it: the steps before it are done
        let detail = if busy || key == " check " { detail } else { String::new() };
        return Some(Progress { step: "Checking how well it works".into(), detail, part: 0.97, now: busy })
    }
    let step = if part > 0.0 { format!("{name}: {:.0}%", part * 100.0) } else { format!("{name}...") };
    Some(Progress { step, detail, part: from + (to - from) * part, now: busy })
}
/// The rest of the line that starts with `start`; `start` can have a number before it, like "6 samples in ".
pub fn after<'a>(output: &'a str, start: &str) -> Option<&'a str> {
    output.lines().find_map(|l| l.trim_start_matches(|c: char| c.is_ascii_digit()).trim_start().strip_prefix(start)).map(str::trim)
}
/// Why it stopped: the last line that says so.
pub fn reason(output: &str, errors: &str) -> Option<String> {
    let says = |l: &str| {
        let word = l.split_once(": ").map_or("", |p| p.0);
        l.starts_with("Stopped: ") || l.starts_with("error: ") || (word.ends_with("Error") && word.chars().all(|c| c.is_alphanumeric() || c == '_'))
    };
    errors.lines().chain(output.lines()).filter(|l| says(l)).last().map(|l| l.strip_prefix("error: ").unwrap_or(l).trim().to_string())
}
