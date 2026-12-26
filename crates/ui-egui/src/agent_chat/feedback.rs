//! 👍 and 👎 on the Assistant's answers.
//!
//! A 👎 saves the question, the answer, the model, the department, the time and an optional note
//! as one line of `<settings folder>/feedback/feedback-<year>-<month>.jsonl`; a 👍 saves only the
//! model, the department and the time. The files stay on this computer: nothing here sends them.
//! Settings › Privacy exports them as one file for the person to send themselves.

use std::path::{Path, PathBuf};

use serde_json::{Value, json};

use super::{AgentChat, Item};
use crate::SolveApp;

/// What the person said about one answer.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Rating {
    pub up: bool,
    /// The saved line's id, and the file it is in.
    id: String,
    file: PathBuf,
    /// The note being typed; none once it is saved (or for a 👍).
    pub note: Option<String>,
}

/// The team's departments, as they start the titles of its tool cards.
const DEPARTMENTS: [&str; 5] = ["Mechanical", "Electronics", "Communication", "Systems", "Review"];

/// `<settings folder>/feedback`. The tests never touch the person's own folder.
pub fn folder() -> Option<PathBuf> {
    if cfg!(test) { None } else { Some(mstudio_engine::control_auth::settings_dir()?.join("feedback")) }
}

impl AgentChat {
    /// The rating of the item at `n`; ratings keep their answer when old items are dropped.
    pub(crate) fn rating_key(&self, n: usize) -> u64 {
        self.evicted_items.saturating_add(n as u64)
    }

    fn feedback_folder(&self) -> Option<PathBuf> {
        self.feedback_dir.clone().or_else(folder)
    }
}

/// The question the answer at `n` answers, and the departments that worked on it.
fn turn_of(chat: &AgentChat, n: usize) -> (String, String) {
    let mut question = String::new();
    let mut departments: Vec<&str> = Vec::new();
    for item in chat.items.get(..n).unwrap_or_default().iter().rev() {
        match item {
            Item::User { text, .. } => {
                question.clone_from(text);
                break;
            }
            Item::Tool { title, .. } => {
                for name in DEPARTMENTS.iter().filter(|name| title.contains(*name)) {
                    if !departments.contains(name) {
                        departments.push(name);
                    }
                }
            }
            _ => {}
        }
    }
    departments.reverse();
    (question, departments.join(", "))
}

/// 👍 or 👎 on the answer at `n`. The same button again takes the rating back.
pub fn rate(app: &mut SolveApp, n: usize, up: bool) {
    if let Err(error) = try_rate(&mut app.agent_chat, n, up, crate::now_ms()) {
        app.set_status(tr!("feedback.failed", error = &error), true);
    }
}

fn try_rate(chat: &mut AgentChat, n: usize, up: bool, now_ms: f64) -> Result<(), String> {
    let Some(Item::Agent { thought: false, text }) = chat.items.get(n) else { return Ok(()) };
    let key = chat.rating_key(n);
    let old = chat.ratings.get(&key).cloned();
    if let Some(old) = &old
        && old.up == up
    {
        replace_line(&old.file, &old.id, None)?;
        chat.ratings.remove(&key);
        return Ok(());
    }
    let time = mstudio_engine::crash::utc((now_ms.max(0.0) / 1000.0) as u64);
    let folder = chat.feedback_folder().ok_or("no settings folder")?;
    let file = folder.join(format!("feedback-{}.jsonl", time.get(..7).unwrap_or("unknown")));
    let id = format!("{}-{key}", now_ms.max(0.0) as u64);
    let (question, departments) = turn_of(chat, n);
    let mut record = json!({
        "id": id,
        "rating": if up { "up" } else { "down" },
        "model": chat.model,
        "department": departments,
        "timestamp": time,
    });
    if !up && let Some(fields) = record.as_object_mut() {
        fields.insert("prompt".into(), Value::String(question));
        fields.insert("answer".into(), Value::String(text.clone()));
        fields.insert("note".into(), Value::String(String::new()));
    }
    std::fs::create_dir_all(&folder).map_err(|e| format!("{}: {e}", folder.display()))?;
    if let Some(old) = old {
        replace_line(&old.file, &old.id, None)?;
    }
    replace_line(&file, &id, Some(&record))?;
    chat.ratings.insert(key, Rating { up, id, file, note: (!up).then(String::new) });
    Ok(())
}

/// Save the note typed for the 👎 on the answer at `n`, and close its box.
pub fn save_note(app: &mut SolveApp, n: usize) {
    match try_save_note(&mut app.agent_chat, n) {
        Ok(true) => app.set_status(tr!("feedback.saved"), false),
        Ok(false) => {}
        Err(error) => app.set_status(tr!("feedback.failed", error = &error), true),
    }
}

fn try_save_note(chat: &mut AgentChat, n: usize) -> Result<bool, String> {
    let key = chat.rating_key(n);
    let Some(rating) = chat.ratings.get_mut(&key) else { return Ok(false) };
    let Some(note) = rating.note.as_deref().map(str::trim) else { return Ok(false) };
    if !note.is_empty() {
        let mut record = lines(&rating.file)?.into_iter().find_map(|line| parsed(&line, &rating.id)).ok_or("its saved line is gone")?;
        if let Some(fields) = record.as_object_mut() {
            fields.insert("note".into(), Value::String(note.to_owned()));
        }
        replace_line(&rating.file, &rating.id, Some(&record))?;
    }
    rating.note = None;
    Ok(true)
}

fn parsed(line: &str, id: &str) -> Option<Value> {
    // Only the lines that can be it are parsed.
    if !line.contains(id) {
        return None;
    }
    serde_json::from_str::<Value>(line).ok().filter(|v| v.get("id").and_then(Value::as_str) == Some(id))
}

fn lines(file: &Path) -> Result<Vec<String>, String> {
    match std::fs::read_to_string(file) {
        Ok(text) => Ok(text.lines().filter(|l| !l.trim().is_empty()).map(str::to_owned).collect()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Vec::new()),
        Err(e) => Err(format!("{}: {e}", file.display())),
    }
}

/// The file with the line of `id` replaced by `record`, or taken out; added when it is new.
fn replace_line(file: &Path, id: &str, record: Option<&Value>) -> Result<(), String> {
    let mut all = lines(file)?;
    let at = all.iter().position(|line| parsed(line, id).is_some());
    match (at, record) {
        (Some(at), Some(record)) => all[at] = record.to_string(),
        (Some(at), None) => {
            all.remove(at);
        }
        (None, Some(record)) => all.push(record.to_string()),
        (None, None) => return Ok(()),
    }
    let mut text = all.join("\n");
    if !text.is_empty() {
        text.push('\n');
    }
    mstudio_engine::io::write_atomic(file, text.as_bytes(), false).map_err(|e| format!("{}: {e}", file.display()))
}

/// All saved feedback, oldest month first, and how many answers it is about.
pub fn collected(folder: &Path) -> Result<(String, usize), String> {
    let entries = match std::fs::read_dir(folder) {
        Ok(entries) => entries,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok((String::new(), 0)),
        Err(e) => return Err(format!("{}: {e}", folder.display())),
    };
    let mut files: Vec<PathBuf> = entries.filter_map(|e| e.ok()).map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "jsonl")).collect();
    files.sort();
    let mut text = String::new();
    let mut count = 0;
    for file in files {
        for line in lines(&file)? {
            text.push_str(&line);
            text.push('\n');
            count += 1;
        }
    }
    Ok((text, count))
}

/// Settings › Privacy › Export feedback: all of it as one file where the person chooses.
pub fn export(app: &mut SolveApp) {
    if app.file_picker_busy() {
        return;
    }
    let found = app.agent_chat.feedback_folder().ok_or_else(|| "no settings folder".to_owned()).and_then(|f| collected(&f));
    let (text, count) = match found {
        Ok((_, 0)) => return app.set_status(tr!("feedback.none"), false),
        Ok(found) => found,
        Err(error) => return app.set_status(tr!("feedback.failed", error = &error), true),
    };
    app.pick_save("mechatronics-studio-feedback.jsonl", &["jsonl"], move |app, path| {
        let Some(path) = path else { return };
        match mstudio_engine::io::write_atomic(Path::new(&path), text.as_bytes(), false) {
            Ok(()) => app.set_status(tr!("feedback.exported", count = &count.to_string()), false),
            Err(error) => app.set_status(tr!("feedback.failed", error = &error.to_string()), true),
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn chat(folder: &Path) -> AgentChat {
        let mut chat = AgentChat::default();
        chat.feedback_dir = Some(folder.to_owned());
        chat.model = "qwen3.6-35b".into();
        chat.items = vec![
            Item::User {
                text: "How thick?".into(),
                image: false,
                pictures: Vec::new(),
                context: Default::default(),
                files: Vec::new(),
                quotes: Vec::new(),
            },
            Item::Tool {
                id: "1".into(),
                title: "Mechanical Lead answers: How thick?".into(),
                kind: "think".into(),
                status: None,
                input: None,
                output: None,
            },
            Item::Agent { thought: false, text: "3 mm\nwalls".into() },
        ];
        chat
    }

    fn records(folder: &Path) -> Vec<Value> {
        collected(folder).unwrap().0.lines().map(|l| serde_json::from_str(l).unwrap()).collect()
    }

    /// 2026-12-25T10:00:00Z.
    const NOW: f64 = 1_798_192_800_000.0;

    #[test]
    fn a_thumbs_down_is_saved_with_its_note_and_taken_back() {
        let dir = tempfile::tempdir().unwrap();
        let mut chat = chat(dir.path());
        try_rate(&mut chat, 2, false, NOW).unwrap();
        let saved = records(dir.path());
        assert_eq!(saved.len(), 1);
        let r = &saved[0];
        assert_eq!((r["prompt"].as_str(), r["answer"].as_str()), (Some("How thick?"), Some("3 mm\nwalls")));
        assert_eq!((r["model"].as_str(), r["department"].as_str()), (Some("qwen3.6-35b"), Some("Mechanical")));
        assert_eq!(r["timestamp"], "2026-12-25T10:00:00Z");
        assert!(dir.path().join("feedback-2026-12.jsonl").is_file());

        let key = chat.rating_key(2);
        chat.ratings.get_mut(&key).unwrap().note = Some(" too thin ".into());
        assert!(try_save_note(&mut chat, 2).unwrap());
        let saved = records(dir.path());
        assert_eq!((saved.len(), saved[0]["note"].as_str()), (1, Some("too thin")));
        assert_eq!(chat.ratings[&key].note, None, "the box closes");

        try_rate(&mut chat, 2, false, NOW).unwrap();
        assert!(records(dir.path()).is_empty() && chat.ratings.is_empty(), "the same button takes it back");
    }

    #[test]
    fn a_thumbs_up_keeps_no_words_and_replaces_a_thumbs_down() {
        let dir = tempfile::tempdir().unwrap();
        let mut chat = chat(dir.path());
        try_rate(&mut chat, 2, false, NOW).unwrap();
        try_rate(&mut chat, 2, true, NOW + 5.0).unwrap();
        let saved = records(dir.path());
        assert_eq!((saved.len(), saved[0]["rating"].as_str()), (1, Some("up")));
        assert!(saved[0].get("prompt").is_none() && saved[0].get("answer").is_none());
        try_rate(&mut chat, 0, true, NOW).unwrap();
        assert_eq!(chat.ratings.len(), 1, "only answers are rated");
    }

    #[test]
    fn nothing_saved_is_an_empty_export() {
        let dir = tempfile::tempdir().unwrap();
        assert_eq!(collected(&dir.path().join("missing")), Ok((String::new(), 0)));
    }
}
