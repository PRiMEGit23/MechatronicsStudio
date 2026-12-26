//! Which answers are marked "estimate": those with numbers that no tool and no source is behind.
//!
//! The same rule as the team's own (`mstudio_team/core/estimate.py`, for LM Studio's chat), applied
//! here to every agent's answers.

use super::{Item, ToolStatus};

/// Whether the answer at `n` has numbers that nothing in its turn backs up: no tool finished
/// before it (one agent asking another is not a tool), and it names no link to a source.
pub fn is_estimate(items: &[Item], n: usize) -> bool {
    let Some(Item::Agent { thought: false, text }) = items.get(n) else { return false };
    // The team's own error messages.
    if text.trim_start().starts_with('⚠') || has_link(text) || !has_numbers(text) {
        return false;
    }
    let turn = items.get(..n).unwrap_or_default().iter().rev().take_while(|item| !matches!(item, Item::User { .. }));
    !turn.into_iter().any(|item| matches!(item, Item::Tool { kind, status: Some(ToolStatus::Completed), .. } if kind != "think"))
}

fn has_link(text: &str) -> bool {
    text.contains("https://") || text.contains("http://")
}

/// Whether `text` has a number standing on its own ("3 mm", "0.5"): not one inside a name ("M3",
/// "ESP32", "v1.2"), a list's numbering or a code block.
pub fn has_numbers(text: &str) -> bool {
    let mut code = false;
    text.lines().any(|line| {
        if line.trim_start().starts_with("```") {
            code = !code;
            return false;
        }
        !code && line_has_number(without_marker(line))
    })
}

/// `line` without what starts a list item, a heading or a quote ("1. ", "- ", "## ").
fn without_marker(line: &str) -> &str {
    let mut rest = line.trim_start();
    while let Some((first, after)) = rest.split_once(char::is_whitespace) {
        let numbering = first.strip_suffix(['.', ')']).is_some_and(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()));
        if !numbering && !first.chars().all(|c| "-*+#>".contains(c)) {
            break;
        }
        rest = after.trim_start();
    }
    rest
}

fn line_has_number(line: &str) -> bool {
    let word = |c: Option<char>| c.is_some_and(|c| c.is_ascii_alphanumeric() || c == '_');
    let (mut before, mut last) = (None, None);
    for c in line.chars() {
        let joined = word(last) || (matches!(last, Some('.' | ',' | '-')) && word(before));
        if c.is_ascii_digit() && !joined {
            return true;
        }
        before = last;
        last = Some(c);
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    fn user() -> Item {
        Item::User {
            text: "How thick?".into(),
            image: false,
            pictures: Vec::new(),
            context: Default::default(),
            files: Vec::new(),
            quotes: Vec::new(),
        }
    }

    fn answer(text: &str) -> Item {
        Item::Agent { thought: false, text: text.into() }
    }

    fn tool(kind: &str, status: ToolStatus) -> Item {
        Item::Tool { id: "1".into(), title: "eng_calc".into(), kind: kind.into(), status: Some(status), input: None, output: None }
    }

    #[test]
    fn numbers_are_told_from_names_and_numbering() {
        for text in ("Use 3 mm walls.|Ø4 hole|about .5 A|1. Wall: 2 mm|Text\n## 6 V supply").split('|') {
            assert!(has_numbers(text), "{text}");
        }
        for text in ["Use an ESP32 and M3 screws.", "1. Pick a servo\n2) Print it", "firmware v1.2", "```\nx = 5\n```", ""] {
            assert!(!has_numbers(text), "{text}");
        }
    }

    #[test]
    fn an_answer_with_numbers_is_an_estimate_until_a_tool_or_a_link_backs_it() {
        assert!(is_estimate(&[user(), answer("3 mm")], 1));
        assert!(!is_estimate(&[user(), answer("Use PETG.")], 1));
        assert!(!is_estimate(&[user(), answer("3 mm, see https://example.com/sheet")], 1));
        assert!(!is_estimate(&[user(), tool("execute", ToolStatus::Completed), answer("3 mm")], 2));
        assert!(is_estimate(&[user(), tool("execute", ToolStatus::Failed), answer("3 mm")], 2), "a failed tool backs nothing");
        assert!(is_estimate(&[user(), tool("think", ToolStatus::Completed), answer("3 mm")], 2), "asking a colleague is not a tool");
        assert!(
            is_estimate(&[user(), tool("read", ToolStatus::Completed), answer("3 mm"), user(), answer("4 mm")], 4),
            "only this turn's tools count"
        );
        assert!(!is_estimate(&[user(), answer("⚠ Model error at port 1234")], 1));
        assert!(!is_estimate(&[user()], 5));
    }
}
