# Mechatronics Studio document icons

The icons a file manager shows for the linked design files: Mechatronics Studio Part (`.mstudiopart`), Assembly
(`.mstudioasm`), Drawing (`.mstudiodwg`) and Drawing Template (`.mstudiodwgt`). `.mstudio` designs keep the app icon.

All four share one document shape, a page with its corner folded, and differ in colour and in what
the page shows, so they stay apart at 16 px: a blue cube (Part), a grey and an orange cube
(Assembly), green views with a title block (Drawing), and an empty purple sheet border with its
title block (Drawing Template). The colours are the light values of the icon palette's accent
ramps (`crates/color/inputs/palette.toml`): base blue, surface orange, sketch green, form purple.
They are fixed colours, not theme roles: the system draws these icons, not Mechatronics Studio.

- `source/*.svg`: the masters (64 unit grid, the UI icons' outline weight).
- `linux/exports/hicolor/<size>/mimetypes/io.tangencylabs.mstudio.<kind>.png`: Linux, FreeBSD,
  Nix, the Flatpak and the Snap, named in `assets/platforms/linux/io.tangencylabs.mstudio.mime.xml`.
- `windows/exports/<kind>.ico`: the MSI installs them in `icons\` and the file types' ProgIds show them.
- `macos/exports/<kind>.icns`: the app bundle's `Resources`, named in `Info.plist`.

After editing a master, regenerate every export together and commit them with it:

```sh
cargo xtask document-icons
```

## Licence

Part of Mechatronics Studio's branding, under the Mechatronics Studio Brand Licence
([THIRD_PARTY_LICENSES.md](../../../THIRD_PARTY_LICENSES.md)), as the app icon. THIRD_PARTY_LICENSES.md lists every file.
