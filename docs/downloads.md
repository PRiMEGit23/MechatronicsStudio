# Downloads

Every platform and package. The links point at the latest release.

- **Windows:** download and run the [installer][windows-msi].
  Also for [ARM64][windows-arm64-msi] and [32-bit][windows-x86-msi] PCs, or as a
  [portable zip][windows-portable] that runs without installing.
- **macOS:** open the disk image for [Apple silicon][macos-dmg] or [Intel][macos-intel-dmg] Macs
  and drag Mechatronics Studio into Applications.
- **Linux:** download the [AppImage][linux-appimage], allow it to run as a program and open it.
  Or install the [.deb][linux-deb] (Ubuntu, Debian, Mint) or [.rpm][linux-rpm] (Fedora,
  openSUSE), or use [Flatpak](https://docs.mstudio.invalid/guide/getting-started.html#linux-flatpak).
  With Snap: download the [.snap file][linux-snap] (ARM64: [.snap file][linux-arm64-snap]) and follow the
  [local installation instructions](https://docs.mstudio.invalid/guide/getting-started.html#linux-snap).
  For ARM64: [AppImage][linux-arm64-appimage], [.deb][linux-arm64-deb], [.rpm][linux-arm64-rpm].
  On Arch Linux: `sudo pacman -U` the [package][linux-arch] (ARM64: [package][linux-arm64-arch]).
- **Web:** [try it in your browser][web-app], no install. This is the latest release. To try
  what is coming, there are two more builds: the [release candidate][web-rc] (the newest
  `-rc` pre-release) and the [edge build][web-edge] (the current `main`, rebuilt on every
  change). Both can break, and a design saved in them may not open in the release, so keep a copy
  of anything you care about. Each keeps its own designs and settings, apart from the release's.


## Code signing

Windows releases will be code signed through the SignPath Foundation: free code signing provided by
[SignPath.io](https://about.signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/). This is being set up; until it's live, the note
below applies. macOS releases are signed with an Apple Developer ID and notarized by Apple (the app
and the disk image carry the notarization ticket), so they open normally.

The Windows downloads aren't signed yet. If SmartScreen warns you, choose **More info**, then
**Run anyway**.

**On Mechatronics Studio 0.11 to 0.14?** Its **Update now** can't install 0.15.0 or later, because the
releases moved to a new address. Download the new version once from the links above; after that,
updating from inside Mechatronics Studio works again ([details](https://docs.mstudio.invalid/guide/updates.html#updating-from-011-to-014)).

Older versions, checksums and other formats are on the releases page (upstream).
Install details, upgrading from earlier builds and building from source are in

[Getting started](https://docs.mstudio.invalid/guide/getting-started.html).

[windows-msi]: upstream release latest
[windows-arm64-msi]: upstream release latest
[windows-x86-msi]: upstream release latest
[windows-portable]: upstream release latest
[macos-dmg]: upstream release latest
[macos-intel-dmg]: upstream release latest
[linux-appimage]: upstream release latest
[linux-deb]: upstream release latest
[linux-rpm]: upstream release latest
[linux-arm64-appimage]: upstream release latest
[linux-arm64-deb]: upstream release latest
[linux-arm64-rpm]: upstream release latest
[linux-snap]: upstream release latest
[linux-arch]: upstream release latest
[linux-arm64-arch]: upstream release latest
[linux-arm64-snap]: upstream release latest
[web-app]: https://mstudio.invalid/app
[web-rc]: https://docs.mstudio.invalid/app-rc/
[web-edge]: https://docs.mstudio.invalid/app-edge/