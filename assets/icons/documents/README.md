# Mechatronics Studio document icons

The icons a file manager shows for the linked design files: Mechatronics Studio Part (`.mstudiopart`), Assembly
(`.mstudioasm`), Drawing (`.mstudiodwg`) and Drawing Template (`.mstudiodwgt`). `.mstudio` designs keep the app icon.

All four share one dark page with a cut corner, in the colours of the app icon, and differ in what
the page shows: a bracket with a hole (Part), two links on a joint (Assembly), a circle with
centre lines (Drawing), and an empty frame with its title block (Drawing Template). The colours
are fixed, not theme roles: the system draws these icons, not Mechatronics Studio.

- `source/*.svg`: the masters (64 unit grid).
- `linux/exports/hicolor/<size>/mimetypes/io.tangencylabs.mstudio.<kind>.png`: Linux, FreeBSD,
  Nix, the Flatpak and the Snap, named in `assets/platforms/linux/io.tangencylabs.mstudio.mime.xml`.
- `windows/exports/<kind>.ico`: the MSI installs them in `icons\` and the file types' ProgIds show them.
- `macos/exports/<kind>.icns`: the app bundle's `Resources`, named in `Info.plist`.

After editing a master, regenerate every export together and commit them with it:

```sh
cargo xtask document-icons
```

## Licence

MIT OR Apache-2.0, like the rest of Mechatronics Studio.
