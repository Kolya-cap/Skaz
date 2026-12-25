# MLX runs every Speech model on the Mac

On Apple Silicon all Speech models run on one engine, MLX, instead of each model bringing its own. A second engine such as ONNX Runtime adds about 80 MB, and one engine means one way to load, unload and share memory.

GigaAM on MLX exists only as a young one-person project, [gigaam-mlx](https://github.com/aystream/gigaam-mlx) (MIT, not on PyPI). We accept that because it also gives true streaming, and pin it to a commit we have read. Model files are pinned to a revision too, so a changed upload cannot reach users.

## Consequences

Windows and Linux need another engine behind the same `Engine` interface (stage 7). Updating gigaam-mlx means reading its changes first.
