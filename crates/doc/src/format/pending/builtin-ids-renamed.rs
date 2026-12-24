//! The built-in library's ids (`mstudio.builtin/…`, a material or appearance a design picks) are
//! saved with the app's new name. A design saved before the rename names them the old way: as it
//! opens, every such id is rewritten to today's spelling (the app's legacy module says how,
//! through `mstudio_format::legacy`), so its picks still find the built-in entries. The last
//! release warns about the newer format number and doesn't find the renamed built-in entries,
//! as for any id it doesn't know.
use serde_json::Value;

/// The built-in library's id prefix today.
const BUILT_IN: &str = "mstudio.builtin/";

pub fn step(v: &mut Value) -> crate::Result<()> {
    rename(v, 0);
    Ok(())
}

fn rename(v: &mut Value, depth: usize) {
    if depth > 256 {
        return;
    }
    match v {
        Value::String(s) => {
            let new = mstudio_format::legacy::current_tag(s);
            if new.starts_with(BUILT_IN) && new != s.as_str() {
                *s = new.into_owned();
            }
        }
        Value::Array(items) => items.iter_mut().for_each(|item| rename(item, depth + 1)),
        Value::Object(fields) => fields.values_mut().for_each(|field| rename(field, depth + 1)),
        _ => {}
    }
}
