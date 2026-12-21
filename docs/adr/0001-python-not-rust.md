# Python, not Rust or Swift

Skaz is written in Python although both reference apps are not: WhisperFish R is Rust and Golosok is Swift. Recognition speed comes from the model engine (MLX, ONNX, CTranslate2, all native code), not from the language that calls it, so Rust would not make Dictation noticeably faster. The Speech models and Cleanup runtimes we want (parakeet-mlx, mlx-whisper, GigaAM, mlx-lm) are Python-first, and the project owner can read Python.

## Consequences

The app bundle is larger and starts slower than a single Rust binary would. Reopen this decision only if bundle size or startup time becomes a real problem for users, not for raw speed.
