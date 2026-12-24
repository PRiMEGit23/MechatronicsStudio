//! Files and links from before the app's rename. This crate knows no old names: the app's legacy
//! module (`mstudio_io::legacy_import`) fills in this hook once at start, and every reader of a
//! format tag, a file extension or an app link asks it for today's spelling. Without the hook
//! (a library user, a test) old spellings are simply not recognised.

use std::borrow::Cow;
use std::sync::OnceLock;

/// What the legacy module translates. Each returns `None` for anything it doesn't know.
#[derive(Clone, Copy)]
pub struct Legacy {
    /// An old format tag (`"<old>/75"`, `"<old>-theme/1"`) to today's (`"mstudio/75"`).
    pub tag: fn(&str) -> Option<String>,
    /// An old design file extension (without the dot, any case) to today's.
    pub extension: fn(&str) -> Option<&'static str>,
    /// An old app link (`<old>://…`) to today's (`mstudio://…`).
    pub link: fn(&str) -> Option<String>,
    /// A plugin manifest or layout file (JSON bytes) with old schema annotations
    /// (`"x-<old>-help"`) to today's (`"x-mstudio-help"`).
    pub plugin_json: fn(&[u8]) -> Option<Vec<u8>>,
    /// The old design extensions (without the dot), newest first: where to look for files an
    /// earlier release wrote, such as its autosaves.
    pub old_design_extensions: &'static [&'static str],
    /// Every old file extension and today's for it (without the dot, lower case).
    pub old_extensions: &'static [(&'static str, &'static str)],
}

static HOOK: OnceLock<Legacy> = OnceLock::new();

/// Fill in the hook (the first call wins).
pub fn install(legacy: Legacy) {
    let _ = HOOK.set(legacy);
}

/// Whether the hook is filled in.
pub fn installed() -> bool {
    HOOK.get().is_some()
}

/// `tag` as this build spells it.
pub fn current_tag(tag: &str) -> Cow<'_, str> {
    match HOOK.get().and_then(|h| (h.tag)(tag)) {
        Some(new) => Cow::Owned(new),
        None => Cow::Borrowed(tag),
    }
}

/// A design file extension (without the dot) as this build spells it: an old one becomes
/// today's, anything else stays as it is.
pub fn current_extension(ext: &str) -> Cow<'_, str> {
    match HOOK.get().and_then(|h| (h.extension)(ext)) {
        Some(new) => Cow::Borrowed(new),
        None => Cow::Borrowed(ext),
    }
}

/// An app link as this build spells it.
pub fn current_link(link: &str) -> Cow<'_, str> {
    match HOOK.get().and_then(|h| (h.link)(link)) {
        Some(new) => Cow::Owned(new),
        None => Cow::Borrowed(link),
    }
}

/// A plugin manifest or layout file with its schema annotations as this build spells them.
pub fn current_plugin_json(text: &[u8]) -> Cow<'_, [u8]> {
    match HOOK.get().and_then(|h| (h.plugin_json)(text)) {
        Some(new) => Cow::Owned(new),
        None => Cow::Borrowed(text),
    }
}

/// The design extensions of earlier releases (without the dot), newest first; empty without the hook.
pub fn old_design_extensions() -> &'static [&'static str] {
    HOOK.get().map_or(&[], |h| h.old_design_extensions)
}

/// The old extensions (without the dot) that read as `ext` today, so a file picker still shows
/// files an earlier release saved; empty without the hook.
pub fn old_extensions_of(ext: &str) -> Vec<&'static str> {
    HOOK.get().map_or(Vec::new(), |h| h.old_extensions.iter().filter(|(_, new)| new.eq_ignore_ascii_case(ext)).map(|&(old, _)| old).collect())
}
