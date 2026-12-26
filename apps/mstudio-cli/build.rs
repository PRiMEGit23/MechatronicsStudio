#![forbid(unsafe_code)]

// The CLI evaluates features on its main thread, and Windows gives a main thread 1 MiB of stack
// unless the binary asks for more: the kernel asks for 8 MiB (`KERNEL_STACK` in
// crates/kernel/src/par.rs), and fillet certification overflows 1 MiB (#15438).
mod build_stamp;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=build_stamp.rs");
    println!("cargo:rerun-if-changed=../../mechatronics/VERSION");
    build_stamp::stamp();
    let windows = std::env::var("CARGO_CFG_TARGET_OS").is_ok_and(|os| os == "windows");
    if windows && std::env::var("CARGO_CFG_TARGET_ENV").is_ok_and(|env| env == "msvc") {
        println!("cargo:rustc-link-arg-bins=/STACK:8388608");
        // As the app does (apps/mstudio/build.rs): opengl32.dll loads only if something calls
        // OpenGL, which the CLI never does (its headless devices use D3D12 or Vulkan), so it starts on
        // Windows Server Core, which has no opengl32.dll. This lets packaging/windows/package.ps1
        // build the CLI in the same cargo invocation as the app, where wgpu's GL backend (turned on
        // by the app's eframe) is compiled into the CLI too.
        // Only the real CLI: the launcher (mstudio-cli-bundle) links no OpenGL at all, and the
        // linker warns (LNK4199) about a delay-load of a library nothing imports.
        println!("cargo:rustc-link-arg-bin=mstudio-cli=/DELAYLOAD:opengl32.dll");
        println!("cargo:rustc-link-arg-bin=mstudio-cli=delayimp.lib");
    }
    if windows {
        let version = std::fs::read_to_string(std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../mechatronics/VERSION"))?;
        let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").ok_or("missing OUT_DIR")?);
        for (program, description) in [
            ("mstudio-cli", "Mechatronics Studio command line"),
            ("mstudio-cli-bundle", "Mechatronics Studio command line"),
            ("mstudio-mcp", "Mechatronics Studio tools for AI agents"),
        ] {
            let rc = out.join(format!("{program}.rc"));
            std::fs::write(&rc, version_resource(version.trim(), program, description))?;
            embed_resource::compile_for(&rc, [program], embed_resource::NONE).manifest_required()?;
        }
    }
    Ok(())
}

/// The Windows version details of one program, as apps/mstudio/build.rs writes the app's.
fn version_resource(version: &str, program: &str, description: &str) -> String {
    let mut numbers = version.split(['-', '+']).next().unwrap_or("").split('.').map(|p| p.parse::<u16>().unwrap_or(0));
    let mut next = || numbers.next().unwrap_or(0);
    let (major, minor, patch) = (next(), next(), next());
    format!(
        "1 VERSIONINFO\nFILEVERSION {major},{minor},{patch},0\nPRODUCTVERSION {major},{minor},{patch},0\nFILEOS 0x40004\nFILETYPE 0x1\n{{\nBLOCK \"StringFileInfo\"\n{{\nBLOCK \"040904B0\"\n{{\nVALUE \"CompanyName\", \"Mechatronics Studio contributors\"\nVALUE \"FileDescription\", \"{description}\"\nVALUE \"FileVersion\", \"{version}\"\nVALUE \"InternalName\", \"{program}\"\nVALUE \"OriginalFilename\", \"{program}.exe\"\nVALUE \"ProductName\", \"Mechatronics Studio\"\nVALUE \"ProductVersion\", \"{version}\"\n}}\n}}\nBLOCK \"VarFileInfo\"\n{{\nVALUE \"Translation\", 0x0409, 1200\n}}\n}}\n"
    )
}
