// The root of each engine test binary includes this file (`include!`), so its tests name these as
// `crate::session()` and so on. Every session a test makes comes from here: the commands of the
// family crates (crates/engine-*) are installed first (`solidcraft_engine_app::install`), and a
// command lookup before that panics.

/// [`solidcraft_engine::Session::default`], with every command family installed.
#[allow(dead_code)]
pub(crate) fn session() -> mstudio_engine::Session {
    mstudio_engine_app::install();
    mstudio_engine::Session::default()
}

/// [`solidcraft_engine::Session::new`], with every command family installed.
#[allow(dead_code)]
pub(crate) fn session_new(doc: mstudio_doc::Document) -> mstudio_engine::Session {
    mstudio_engine_app::install();
    mstudio_engine::Session::new(doc)
}

/// [`solidcraft_engine::Session::opened_at`], with every command family installed.
#[allow(dead_code)]
pub(crate) fn session_opened_at(
    doc: mstudio_doc::Document,
    saved: Option<&mstudio_doc::SavedModel>,
    path: Option<&str>,
) -> mstudio_engine::Session {
    mstudio_engine_app::install();
    mstudio_engine::Session::opened_at(doc, saved, path)
}
