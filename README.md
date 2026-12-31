# Leonardo for Mac

![Leonardo](Sources/LeonardoApp/Resources/AboutBanner.png)

Read and edit Markdown documents, fill in forms and work with local project folders on Apple Silicon Macs running macOS 14 or later. No account is needed to work offline.

[Download the stable release](https://github.com/PinedaTec-EU/Leonardo.app/releases/latest) · [All releases and betas](https://github.com/PinedaTec-EU/Leonardo.app/releases) · [Primeros pasos](doc/downloads/guia.md) · [Getting started](doc/downloads/english.md)

Choose the signed **LeonardoMD-…zip** release asset, extract it and move **LeonardoMD.app** to Applications. GitHub's automatic source archives are for developers. Keep your existing application and preferences when using the built-in updater. Choose **Preferences → Updates → Beta** to test a prerelease or stay on Stable. Switching back to Stable never downgrades your installation.

- [User guide](doc/user-guide.md) · [Guía del usuario](doc/user-guide-es.md)
- [Updates and manual installation](doc/downloads/actualizaciones.md)
- [Document formats and examples](doc/format/README.md)
- [Leonardo Format plugin](doc/plugins/leonardo-format.md)

## Build from source

This repository contains the public macOS application, its helper, reusable Swift libraries, tests, documentation and examples. The iPhone and iPad application is maintained separately.

With Xcode and Swift 6 installed on macOS, run `swift test` to test the package and `./scripts/build-app.sh` to create a local app in `output/LeonardoMD.app`. Local builds do not enable signed updates. The public source starts with a clean snapshot. Local builds start with an empty release-notes history. The signed migration packages retain their original release metadata.

[MIT license](LICENSE). Vendored resources include their respective notices.
