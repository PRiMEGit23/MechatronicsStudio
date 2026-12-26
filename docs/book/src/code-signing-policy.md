# Code signing and privacy

## What is signed

Nothing yet. The Windows installer and the programs in it are not code-signed, so SmartScreen warns
that they are from an unknown publisher. Each release lists the SHA-256 of the installer in
`SHA256SUMS.txt`: compare it before you run the file.

Mechatronics Studio is built from the public source in
[PRiMEGit23/MechatronicsStudio](https://github.com/PRiMEGit23/MechatronicsStudio).

## Who maintains it

[PRiMEGit23](https://github.com/PRiMEGit23) maintains and publishes Mechatronics Studio. It is a fork of
an open-source CAD project; [THIRD_PARTY_LICENSES.md](https://github.com/PRiMEGit23/MechatronicsStudio/blob/mechatronics-studio/THIRD_PARTY_LICENSES.md)
credits that project and everything else it includes.

## Privacy

Mechatronics Studio runs locally. Nothing is sent online unless you add an API key or ask for something
that needs the internet. There are no usage statistics, no crash uploads and no update check.
[Privacy](https://github.com/PRiMEGit23/MechatronicsStudio/blob/mechatronics-studio/docs/privacy.md) lists what can go online, and only when you choose it.
