// Mechatronics Studio's own icons for its ENGINEERING commands and panels (64-unit grid, the
// shared palette roles), added to the icon set at start-up.
pub const ICONS: &[(&str, &str)] = &[
    (
        "ms_parts",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Parts</title><path d="M46.7224 38.5L32 47L17.2776 38.5L17.2776 21.5L32 13L46.7224 21.5Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M25 30A7 7 0 1 0 39 30A7 7 0 1 0 25 30Z" fill="#e2e8ef" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M26 47L38 47L38 57L26 57Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_wiring",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Wiring</title><path d="M6 8L20 8L20 20L6 20Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M44 44L58 44L58 56L44 56Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M20 14C40 14 24 50 44 50" fill="none" stroke="#236ead" stroke-width="4.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M8 20L8 26M18 20L18 26" fill="none" stroke="#34465b" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/><path d="M46 44L46 38M56 44L56 38" fill="none" stroke="#34465b" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_route",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Route Wire</title><path d="M5 52A5 5 0 1 0 15 52A5 5 0 1 0 5 52Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M49 12A5 5 0 1 0 59 12A5 5 0 1 0 49 12Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M26 30A4 4 0 1 0 34 30A4 4 0 1 0 26 30Z" fill="#e2e8ef" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M14 49L27 33M33 27L50 15" fill="none" stroke="#236ead" stroke-width="4.2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_wires3d",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Show 3D Wires</title><path d="M8 48C8 26 30 40 32 24C34 10 52 10 56 16" fill="none" stroke="#236ead" stroke-width="8" stroke-linejoin="round" stroke-linecap="round"/><path d="M8 48C8 26 30 40 32 24C34 10 52 10 56 16" fill="none" stroke="#b9ddf8" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_harness_docs",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Harness Documents</title><path d="M14 6L40 6L50 16L50 58L14 58Z" fill="#e2e8ef" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M40 6L40 16L50 16" fill="none" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M20 28L44 28M20 36L44 36M20 44L36 44" fill="none" stroke="#236ead" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_simulate",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Simulate</title><path d="M6 8L12 8L12 56L6 56Z" fill="#8e9faf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M12 26L56 26L56 36L12 36Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M50 6L50 20M44 14L50 21L56 14" fill="none" stroke="#236ead" stroke-width="3.6" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_analyse",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Analyse</title><path d="M6 8L12 8L12 56L6 56Z" fill="#8e9faf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M12 26L27 26L27 36L12 36Z" fill="#c06f00" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M27 26L42 26L42 36L27 36Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M42 26L56 26L56 36L42 36Z" fill="#b9ddf8" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M12 26L56 26L56 36L12 36Z" fill="none" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_stress",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Show Stress</title><path d="M8 10L18 10L18 54L8 54Z" fill="#c06f00" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M24 22L34 22L34 54L24 54Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M40 34L50 34L50 54L40 54Z" fill="#b9ddf8" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M6 56L58 56" fill="none" stroke="#34465b" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_electronics",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Electronics</title><path d="M12 12L52 12L52 52L12 52Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M22 12L22 4M22 52L22 60M12 22L4 22M52 22L60 22" fill="none" stroke="#34465b" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><path d="M32 12L32 4M32 52L32 60M12 32L4 32M52 32L60 32" fill="none" stroke="#34465b" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><path d="M42 12L42 4M42 52L42 60M12 42L4 42M52 42L60 42" fill="none" stroke="#34465b" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><path d="M18 21A3 3 0 1 0 24 21A3 3 0 1 0 18 21Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_firmware",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Firmware</title><path d="M22 16L8 32L22 48" fill="none" stroke="#236ead" stroke-width="4.6" stroke-linejoin="round" stroke-linecap="round"/><path d="M42 16L56 32L42 48" fill="none" stroke="#236ead" stroke-width="4.6" stroke-linejoin="round" stroke-linecap="round"/><path d="M36 10L28 54" fill="none" stroke="#34465b" stroke-width="3.6" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_calculate",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Calculate</title><path d="M14 6L50 6L50 58L14 58Z" fill="#e2e8ef" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M20 12L44 12L44 24L20 24Z" fill="#b9ddf8" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M20.4 33A2.6 2.6 0 1 0 25.6 33A2.6 2.6 0 1 0 20.4 33Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M20.4 42A2.6 2.6 0 1 0 25.6 42A2.6 2.6 0 1 0 20.4 42Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M20.4 51A2.6 2.6 0 1 0 25.6 51A2.6 2.6 0 1 0 20.4 51Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M29.4 33A2.6 2.6 0 1 0 34.6 33A2.6 2.6 0 1 0 29.4 33Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M29.4 42A2.6 2.6 0 1 0 34.6 42A2.6 2.6 0 1 0 29.4 42Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M29.4 51A2.6 2.6 0 1 0 34.6 51A2.6 2.6 0 1 0 29.4 51Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M38.4 33A2.6 2.6 0 1 0 43.6 33A2.6 2.6 0 1 0 38.4 33Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M38.4 42A2.6 2.6 0 1 0 43.6 42A2.6 2.6 0 1 0 38.4 42Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/><path d="M38.4 51A2.6 2.6 0 1 0 43.6 51A2.6 2.6 0 1 0 38.4 51Z" fill="#34465b" stroke="#34465b" stroke-width="1" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_project",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Project</title><path d="M12 10L52 10L52 58L12 58Z" fill="#e2e8ef" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M24 6L40 6L40 14L24 14Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M19 26L23 30L30 22M19 42L23 46L30 38" fill="none" stroke="#236ead" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"/><path d="M35 27L46 27M35 43L46 43" fill="none" stroke="#34465b" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_motion",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Motion</title><path d="M8 50L34 50L34 58L8 58Z" fill="#8e9faf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M17 50L23 50L30 26L24 24Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M22 25A5 5 0 1 0 32 25A5 5 0 1 0 22 25Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M29 21L50 12L53 18L31 28Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M52 15L58 9M52 15L59 20" fill="none" stroke="#236ead" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_torque",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Torque Check</title><path d="M24 32A8 8 0 1 0 40 32A8 8 0 1 0 24 32Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M12 32A20 20 0 1 1 32 52" fill="none" stroke="#236ead" stroke-width="4.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M26 46L32 52L26 58" fill="none" stroke="#236ead" stroke-width="4.2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_urdf",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Export URDF</title><path d="M6 50L28 50L28 58L6 58Z" fill="#8e9faf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M13 50L19 50L24 30L18 28Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M16.5 29A4.5 4.5 0 1 0 25.5 29A4.5 4.5 0 1 0 16.5 29Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M23 25L36 18L39 24L25 32Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M44 40L58 40M52 33L59 40L52 47" fill="none" stroke="#236ead" stroke-width="3.8" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_make",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Make</title><path d="M10 6L54 6L54 20L10 20Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M24 20L40 20L35 34L29 34Z" fill="#8e9faf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M32 34L32 40" fill="none" stroke="#236ead" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><path d="M12 44L52 44L52 50L12 50Z" fill="#328bd3" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M18 38L46 38L46 44L18 44Z" fill="#b9ddf8" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_print_check",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Check Print</title><path d="M6 6L40 6L40 18L6 18Z" fill="#b8c3cf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M16 18L30 18L26 30L20 30Z" fill="#8e9faf" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M6 42L40 42L40 50L6 50Z" fill="#b9ddf8" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M38 44L46 52L60 34" fill="none" stroke="#236ead" stroke-width="4.6" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
    (
        "ms_stl",
        r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><title>Export STL</title><path d="M10 52L32 8L54 52Z" fill="#e2e8ef" stroke="#34465b" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/><path d="M21 30L43 30L32 52L21 30M10 52L21 30M54 52L43 30" fill="none" stroke="#34465b" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/><path d="M32 8L32 52" fill="none" stroke="#236ead" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>"##,
    ),
];

/// Add the icons (once; adding a name again does nothing).
pub fn install() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(add_all);
}

fn add_all() {
    for (name, src) in ICONS {
        if let Err(e) = crate::ui_kit::icons::add(name, src) {
            log::warn!("icon {name}: {e}");
        }
    }
}
