// The window of the wake word maker: type a phrase, listen, make. The work is done by make.ps1, which has to be in the same folder.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod app;
mod text;
mod win;

fn main() {
    let Some(root) = app::find_root() else {
        win::ask(None, "Wake Word Maker", "make.ps1 is missing. Unpack the whole download, and keep Wake Word Maker.exe in that folder.", win::Buttons::Ok);
        return;
    };
    if let Err(e) = app::App::open(root).and_then(|a| a.run()) {
        win::ask(None, "Wake Word Maker", &format!("The window could not be opened: {e}"), win::Buttons::Ok);
    }
}
