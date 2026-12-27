# The Mac app: PyInstaller and our own certificate

PyInstaller packs Skaz.app. Measured in December 2026, it gave the smallest working app: 286 MB, against 342 MB with Nuitka and 540 MB with Briefcase, which we did not get to transcribe. py2app could not pack our libraries.

We do not pay for an Apple Developer account, so macOS warns before the first start and the user has to allow Skaz in System Settings. We sign with our own free certificate anyway. macOS remembers the microphone permission for a signature. Without a certificate every build has a new one and counts as a new app. With it, all versions are the same app.

The app needs macOS 15, the oldest version MLX has a build for, and Apple Silicon.

## Consequences

Skaz is built on the owner's Mac, where the key is, not in CI. Whoever has the key can make an app that macOS takes for Skaz, microphone included. If the key is lost, users allow the microphone once more.
