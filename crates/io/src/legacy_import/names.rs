//! Format tags, design extensions and app links as earlier releases spelled them, translated to
//! today's spelling for every reader through `mstudio_format::legacy` ([`install`]).

use mstudio_format::legacy::Legacy;

/// The app's old code name, as tags, links and extensions spelled it.
const OLD: &str = "solidcraft";
/// Today's code name.
const NEW: &str = "mstudio";

/// Old design extensions (without the dot), newest first, and today's for each; then the other
/// old file extensions.
const DESIGN_EXTENSIONS: [(&str, &str); 4] = [("sc", "mstudio"), ("scprt", "mstudiopart"), ("scasm", "mstudioasm"), (OLD, "mstudio")];
const OTHER_EXTENSIONS: [(&str, &str); 2] = [("scdwg", "mstudiodwg"), ("scdwgt", "mstudiodwgt")];
/// Every old extension and today's, designs first.
const ALL_EXTENSIONS: [(&str, &str); 6] =
    [DESIGN_EXTENSIONS[0], DESIGN_EXTENSIONS[1], DESIGN_EXTENSIONS[2], DESIGN_EXTENSIONS[3], OTHER_EXTENSIONS[0], OTHER_EXTENSIONS[1]];
/// The old design extensions alone, newest first.
pub const OLD_DESIGN_EXTENSIONS: [&str; 4] = [DESIGN_EXTENSIONS[0].0, DESIGN_EXTENSIONS[1].0, DESIGN_EXTENSIONS[2].0, DESIGN_EXTENSIONS[3].0];

/// The content type an earlier release signed its provenance manifests under.
pub const OLD_PROVENANCE_CONTENT_TYPE: &str = "application/vnd.solidcraft.provenance-manifest+cbor";

/// The product name earlier releases wrote into the STEP and IGES files they exported.
pub const OLD_PRODUCT: &str = "SolidCraft";

/// The command-line programs of earlier releases, as an AI client's settings may still name them.
pub const OLD_PROGRAMS: [&str; 2] = [OLD, "solidcraft-cli"];

/// What earlier releases wrote into the recovery lock files they own.
pub const OLD_RECOVERY_LOCK: &[u8] = b"solidcraft-recovery-lock\n";

/// The key earlier releases kept the preferences under in the app's storage.
pub const OLD_PREFS_KEY: &str = "solidcraft.prefs";

/// Settings an earlier release saved (JSON text), with its own ids (`"solidcraft.browser"`,
/// `"solidcraft-95"`, the `"solidcraft"` keyboard profile) spelled today's way. Only a whole
/// quoted name or the start of one changes, so a path or a name that holds the word stays.
pub fn settings(text: &str) -> String {
    let mut out = text.to_owned();
    for end in [".", "-", "\"", "\\\""] {
        out = out.replace(&format!("\"{OLD}{end}"), &format!("\"{NEW}{end}"));
    }
    out
}

/// MCP server entries earlier setups wrote into AI clients' settings, taken out when their
/// command is ours.
pub const OLD_MCP_SERVERS: [&str; 2] = [OLD, "solidcraft-live"];

/// `"solidcraft/75"`, `"solidcraft-theme/1"`, `"solidcraft.builtin/…"` → the same with today's name.
pub fn tag(tag: &str) -> Option<String> {
    let rest = tag.strip_prefix(OLD)?;
    rest.starts_with(['/', '-', '.']).then(|| format!("{NEW}{rest}"))
}

/// An old file extension (any case, without the dot) → today's.
pub fn extension(ext: &str) -> Option<&'static str> {
    ALL_EXTENSIONS.iter().find(|(old, _)| ext.eq_ignore_ascii_case(old)).map(|&(_, new)| new)
}

/// `solidcraft://…` (any case) → `mstudio://…`.
pub fn link(link: &str) -> Option<String> {
    let scheme = link.get(..OLD.len() + 3)?;
    scheme.eq_ignore_ascii_case(&format!("{OLD}://")).then(|| format!("{NEW}://{}", &link[OLD.len() + 3..]))
}

/// A plugin's JSON whose schemas annotate with `"x-solidcraft-…"` → `"x-mstudio-…"`.
pub fn plugin_json(text: &[u8]) -> Option<Vec<u8>> {
    let text = std::str::from_utf8(text).ok()?;
    let old = format!("\"x-{OLD}-");
    text.contains(&old).then(|| text.replace(&old, &format!("\"x-{NEW}-")).into_bytes())
}

/// The metadata block of an exported drawing or picture, with the stamp an earlier release wrote
/// (`<sc:design-hash>` in its own namespace) spelled as today's.
pub fn stamp_elements(text: &str) -> std::borrow::Cow<'_, str> {
    if !text.contains("urn:solidcraft:export-stamp:1") {
        return text.into();
    }
    text.replace("urn:solidcraft:export-stamp:1", crate::export_stamp::NAMESPACE)
        .replace("<sc:", "<ms:")
        .replace("</sc:", "</ms:")
        .replace("xmlns:sc=", "xmlns:ms=")
        .into()
}

/// The `key=value` of a stamp entry an earlier release wrote into a STEP file's description.
pub fn stamp_entry(entry: &str) -> Option<&str> {
    entry.strip_prefix(OLD)?.strip_prefix(':')
}

/// Fill in `mstudio_format::legacy`'s hook (once; later calls do nothing).
pub fn install() {
    mstudio_format::legacy::install(Legacy {
        tag,
        extension,
        link,
        plugin_json,
        old_design_extensions: &OLD_DESIGN_EXTENSIONS,
        old_extensions: &ALL_EXTENSIONS,
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn old_tags_read_as_todays() {
        assert_eq!(tag("solidcraft/75").as_deref(), Some("mstudio/75"));
        assert_eq!(tag("solidcraft-theme/1").as_deref(), Some("mstudio-theme/1"));
        assert_eq!(tag("solidcraft.builtin/x").as_deref(), Some("mstudio.builtin/x"));
        assert_eq!(tag("solidcraftx/1"), None);
        assert_eq!(tag("mstudio/75"), None);
        assert_eq!(tag("Solidcraft/75"), None, "tags are written in lower case");
    }

    #[test]
    fn old_extensions_and_links_read_as_todays() {
        assert_eq!(extension("SC"), Some("mstudio"));
        assert_eq!(extension("scprt"), Some("mstudiopart"));
        assert_eq!(extension("scasm"), Some("mstudioasm"));
        assert_eq!(extension("scdwg"), Some("mstudiodwg"));
        assert_eq!(extension("scdwgt"), Some("mstudiodwgt"));
        assert_eq!(extension("solidcraft"), Some("mstudio"));
        assert_eq!(extension("step"), None);
        assert_eq!(link("SolidCraft://open?path=a").as_deref(), Some("mstudio://open?path=a"));
        assert_eq!(link("mstudio://open"), None);
        assert_eq!(link("solid"), None);
    }

    #[test]
    fn old_plugin_annotations_read_as_todays() {
        let old = br#"{"properties":{"a":{"x-solidcraft-help":"see x-solidcraft-help"}}}"#;
        assert_eq!(plugin_json(old).unwrap(), br#"{"properties":{"a":{"x-mstudio-help":"see x-solidcraft-help"}}}"#);
        assert_eq!(plugin_json(br#"{"x-mstudio-help":"b"}"#), None);
    }

    #[test]
    fn saved_settings_read_with_todays_ids() {
        let old = r#"{"theme":"solidcraft-95","keyboard_profile":"solidcraft","layout":{"solidcraft.browser":1},"inner":"{\"id\":\"solidcraft.history\",\"k\":\"solidcraft\"}","path":"C:/solidcraft/solidcraft-part.step"}"#;
        let new = settings(old);
        assert_eq!(
            new,
            r#"{"theme":"mstudio-95","keyboard_profile":"mstudio","layout":{"mstudio.browser":1},"inner":"{\"id\":\"mstudio.history\",\"k\":\"mstudio\"}","path":"C:/solidcraft/solidcraft-part.step"}"#
        );
        assert_eq!(settings(&new), new, "today's settings stay as they are");
    }

    #[test]
    fn the_hook_reads_old_spellings_everywhere() {
        install();
        assert_eq!(mstudio_format::legacy::current_tag("solidcraft-drawing/3"), "mstudio-drawing/3");
        assert_eq!(mstudio_format::legacy::current_extension("scdwg"), "mstudiodwg");
        assert!(crate::is_design_path("old.solidcraft") && crate::is_design_path("old.sc") && crate::is_drawing_path("d.scdwg"));
        assert!(crate::is_template_path("t.scdwgt"));
        assert_eq!(mstudio_format::legacy::old_design_extensions()[0], "sc");
        assert_eq!(mstudio_format::legacy::old_extensions_of("mstudio"), ["sc", "solidcraft"]);
        assert_eq!(crate::formats::for_path("a.SC").map(|f| f.id), Some("design"));
        assert!(crate::formats::open_extensions(true).contains(&"scdwg"));
    }

    #[test]
    fn a_design_saved_under_the_old_name_opens() {
        install();
        let saved = crate::write_design(&mstudio_doc::Document::default()).unwrap();
        let text = String::from_utf8(saved).unwrap();
        assert!(text.contains("\"mstudio/"), "new designs carry today's tag");
        let old = text.replace("\"mstudio/", &format!("\"{OLD}/"));
        let doc = crate::read_design(old.as_bytes()).unwrap();
        assert!(String::from_utf8(crate::write_design(&doc).unwrap()).unwrap().contains("\"mstudio/"), "saved again with today's tag");
    }
}
