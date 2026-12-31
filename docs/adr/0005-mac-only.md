# Only for Macs with Apple Silicon

Skaz runs on Macs with Apple Silicon and nowhere else. Windows and Linux were planned for later. We dropped that plan.

A version for them would be a second app, not a copy of this one. Every Speech model runs on MLX (ADR 0003), which uses the GPU of any Apple Silicon Mac. As of December 2026, on Windows and Linux MLX needs an NVIDIA card or runs on the processor alone, and we have not tried our models there. The Hotkey, start at login and the app bundle are written for macOS and would have to be made and tested again for each system. We put that time into the Mac app.

On Windows and Linux we recommend [Handy](https://github.com/cjpais/Handy). It is free, open source and works offline too.

## Consequences

ADR 0003 calls Windows and Linux stage 7. That no longer applies.

CI still checks the code on Ubuntu because it is quick, about 20 seconds. This is not Linux support. The platform markers in `pyproject.toml` stay for this check: they keep MLX off Ubuntu.
