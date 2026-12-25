//! Files earlier releases saved (their extensions, their format ids) open, are saved under today's
//! names and open again. The samples are real files of the last release under the old name; the old
//! names themselves are known only to `mstudio_io::legacy_import`, so this file asks it for them.

use mstudio_engine::Session;
use mstudio_io::legacy_import::{OLD_DESIGN_EXTENSIONS, OLD_PROGRAMS, install};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};

/// A folder of its own holding copies of the samples, removed at the end.
struct Samples(PathBuf);

impl Samples {
    fn new(tag: &str) -> Samples {
        let from = Path::new(env!("CARGO_MANIFEST_DIR")).join("../io/src/legacy_import/samples");
        let dir = std::env::temp_dir().join(format!("mstudio-legacy-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for entry in std::fs::read_dir(from).unwrap() {
            let entry = entry.unwrap();
            std::fs::copy(entry.path(), dir.join(entry.file_name())).unwrap();
        }
        Samples(dir)
    }

    fn path(&self, name: &str) -> PathBuf {
        self.0.join(name)
    }

    /// The one sample whose stem is `stem`, whatever its old extension.
    fn only(&self, stem: &str) -> PathBuf {
        let mut found = std::fs::read_dir(&self.0).unwrap().map(|e| e.unwrap().path()).filter(|p| p.file_stem().is_some_and(|s| s == stem));
        let path = found.next().unwrap();
        assert!(found.next().is_none());
        path
    }
}

impl Drop for Samples {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn open(path: &Path) -> Session {
    install();
    let mut s = crate::session();
    s.execute("doc.open", &json!({"path": path})).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    s
}

fn volume(s: &Session) -> f64 {
    s.world_state().unwrap().bodies.iter().map(|b| mstudio_kernel::measure(&b.body).unwrap().volume).sum()
}

/// What a design is, apart from its name and the format it was read from.
fn timeline(s: &Session) -> (Value, Value) {
    let doc: Value = serde_json::from_str(&s.doc.to_json()).unwrap();
    (doc["features"].clone(), doc["parameters"].clone())
}

fn free_of_the_old_name(path: &Path) {
    let design = mstudio_io::read_design(&std::fs::read(path).unwrap()).unwrap();
    let text = design.to_json().to_lowercase();
    assert!(!text.contains(OLD_PROGRAMS[0]), "{} still holds the old name", path.display());
}

#[test]
fn every_old_design_file_opens_saves_under_the_new_name_and_opens_again() {
    let samples = Samples::new("designs");
    for (i, ext) in OLD_DESIGN_EXTENSIONS.into_iter().enumerate() {
        let old = samples.path(&format!("old-part.{ext}"));
        let before = std::fs::read(&old).unwrap();
        let mut s = open(&old);
        assert!((volume(&s) - 40.0 * 30.0 * 10.0).abs() < 1e-6, "{ext}");
        assert!(s.doc.newer_file.is_none(), "{ext}: an old file is not a newer version's");
        let was = timeline(&s);

        let new_ext = mstudio_format::legacy::current_extension(ext);
        assert!(new_ext.starts_with("mstudio"), "{ext} -> {new_ext}");
        // Save As names the design after the file, so the file is not named after the old extension.
        let new = samples.path(&format!("new-{i}.{new_ext}"));
        s.execute("file.save_as", &json!({"path": new})).unwrap();
        free_of_the_old_name(&new);
        assert_eq!(std::fs::read(&old).unwrap(), before, "{ext}: Save As leaves the old file alone");

        let mut again = open(&new);
        assert_eq!(timeline(&again), was, "{ext}");
        // Still parametric, not only its saved bodies.
        again.execute("parameters.change", &json!({"name": "len", "expression": "50"})).unwrap();
        assert!((volume(&again) - 50.0 * 30.0 * 10.0).abs() < 1e-6, "{ext}");
    }
}

#[test]
fn an_old_format_id_in_a_json_design_is_read_and_written_as_todays() {
    let samples = Samples::new("tags");
    let mut s = crate::session();
    s.execute("solid.box", &json!({"length": 2, "width": 3, "height": 4})).unwrap();
    let mut doc: Value = serde_json::from_str(&s.doc.to_json()).unwrap();
    let format = doc["format"].as_str().unwrap().to_owned();
    let version = format.strip_prefix("mstudio/").unwrap();
    doc["format"] = json!(format!("{}/{version}", OLD_PROGRAMS[0]));
    let old = samples.path(&format!("tagged.{}", OLD_DESIGN_EXTENSIONS[0]));
    std::fs::write(&old, doc.to_string()).unwrap();

    let mut read = open(&old);
    assert_eq!(read.doc.format, format);
    assert!((volume(&read) - 24.0).abs() < 1e-9);
    let new = samples.path("tagged-new.mstudio");
    read.execute("file.save_as", &json!({"path": new})).unwrap();
    free_of_the_old_name(&new);
    assert!((volume(&open(&new)) - 24.0).abs() < 1e-9);
}

#[test]
fn an_old_drawing_and_template_open_save_under_the_new_names_and_open_again() {
    let samples = Samples::new("drawings");
    let sheets = |s: &Session| serde_json::to_value(&s.doc.drawings.first().unwrap().sheets).unwrap();
    // A drawing file opens the design it draws, an old file beside it.
    let mut s = open(&samples.only("old-drawing"));
    let was = sheets(&s);
    assert!((volume(&s) - 12_000.0).abs() < 1e-6);
    s.execute("file.save_as", &json!({"path": samples.path("plate.mstudio")})).unwrap();
    let drawing = samples.path("plate.mstudiodwg");
    s.execute("drawing.save_file", &json!({"path": drawing})).unwrap();
    s.execute("file.save", &json!({})).unwrap();
    let again = open(&drawing);
    assert_eq!(sheets(&again), was);

    let mut s = open(&samples.path("plate.mstudio"));
    s.execute("drawing.create", &json!({"name": "From old", "template": samples.only("old-template")})).unwrap();
    let template = samples.path("shop.mstudiodwgt");
    s.execute("drawing.template.save", &json!({"path": template})).unwrap();
    s.execute("drawing.create", &json!({"name": "From new", "template": template})).unwrap();
}
