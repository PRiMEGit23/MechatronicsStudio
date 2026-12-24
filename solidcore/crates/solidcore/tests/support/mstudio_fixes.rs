//! Mechatronics Studio's fix preset (`core::fixes()` in Mechatronics Studio's `crates/smlib/src/core.rs`): every
//! `UpstreamFixes` flag on. A fix that is broken is fixed or removed in solidcore, never held
//! off in Mechatronics Studio.
//!
//! Other crates' tests include this file by path (`#[path]`), each using part of it.
#![allow(dead_code)] // a test helper

use solidcore::kernel::UpstreamFixes;

/// Every `UpstreamFixes` flag on, as Mechatronics Studio runs.
pub fn mstudio_fixes() -> UpstreamFixes {
    UpstreamFixes::all()
}

/// The names of the flags [`mstudio_fixes`] turns on, sorted by name (as
/// `UpstreamFixes::NAMES`).
pub fn mstudio_fix_names() -> Vec<&'static str> {
    mstudio_fixes()
        .flags()
        .filter(|&(_, on)| on)
        .map(|(name, _)| name)
        .collect()
}
