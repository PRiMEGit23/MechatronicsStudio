//! Application mark: Mechatronics Studio's M with its amber joint, shared by desktop, packaging and
//! CLI. (The upstream project's mark is not used: its name, logo and app icon are not ours to ship.)

/// Render the application mark as row-major, straight-alpha RGBA pixels.
///
/// Returns an error unless `size` is in `1..=2048`; the image is `size` pixels square.
pub fn rgba(size: usize) -> Result<Vec<u8>, String> {
    if !(1..=2048).contains(&size) {
        return Err("icon size must be 1..=2048".into());
    }
    studio_mark(size).ok_or_else(|| "the application mark could not be decoded".into())
}

#[cfg(test)]
mod tests {
    #[test]
    fn mark_at_window_and_package_sizes() {
        for size in [16, 24, 32, 48, 64, 128, 256] {
            let pixels = super::rgba(size).expect("valid size");
            assert_eq!(pixels.len(), size * size * 4);
        }
        assert!(super::rgba(0).is_err());
        assert!(super::rgba(2049).is_err());
    }
}

/// Mechatronics Studio's mark at `size` pixels, box-filtered (or, above 256, repeated) from 256.
fn studio_mark(size: usize) -> Option<Vec<u8>> {
    const SRC: &[u8] = include_bytes!("studio_mark_256.rgba");
    const N: usize = 256;
    if SRC.len() != N * N * 4 {
        return None;
    }
    let mut out = vec![0u8; size * size * 4];
    for y in 0..size {
        for x in 0..size {
            let (x0, x1) = (x * N / size, ((x + 1) * N / size).max(x * N / size + 1));
            let (y0, y1) = (y * N / size, ((y + 1) * N / size).max(y * N / size + 1));
            let mut acc = [0u32; 4];
            for sy in y0..y1 {
                for sx in x0..x1 {
                    let i = (sy * N + sx) * 4;
                    let a = u32::from(SRC[i + 3]);
                    for c in 0..3 {
                        acc[c] += u32::from(SRC[i + c]) * a;
                    }
                    acc[3] += a;
                }
            }
            let count = ((x1 - x0) * (y1 - y0)) as u32;
            let o = (y * size + x) * 4;
            for c in 0..3 {
                if let Some(v) = acc[c].checked_div(acc[3]) {
                    out[o + c] = v as u8;
                }
            }
            out[o + 3] = (acc[3] / count) as u8;
        }
    }
    Some(out)
}
