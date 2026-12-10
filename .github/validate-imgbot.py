"""Validate ImgBot changes using Git objects from a trusted base checkout."""
import io
import subprocess
import sys
from pathlib import PurePosixPath

from PIL import Image, ImageOps

base, head, current = sys.argv[1:]
Image.MAX_IMAGE_PIXELS = 12_000_000

def git(*args):
    return subprocess.check_output(["git", *args])

def image(tree, path):
    entry = git("ls-tree", tree, "--", path).split(b" ", 2)
    if entry[:2] != [b"100644", b"blob"]:
        raise ValueError(f"Expected a regular image file: {path}")
    data = git("show", f"{tree}:{path}")
    if len(data) > 8_000_000:
        raise ValueError(f"Image exceeds the validation limit: {path}")
    with Image.open(io.BytesIO(data)) as original:
        expected_format = "PNG" if path.endswith(".png") else "JPEG"
        if original.format != expected_format or getattr(original, "n_frames", 1) != 1:
            raise ValueError(f"Unexpected image format: {path}")
        decoded = ImageOps.exif_transpose(original).convert("RGBA")
        return len(data), decoded.size, decoded.tobytes(), original.info.get("icc_profile")

changes = git("diff", "--no-renames", "--name-status", "-z", base, head).decode().split("\0")[:-1]
if not changes:
    raise ValueError("No changes to validate")

for status, path in zip(changes[::2], changes[1::2], strict=True):
    parts = PurePosixPath(path)
    if status != "M" or parts.parts[0] not in {"solvepao", "blog"} or parts.suffix not in {".png", ".jpg", ".jpeg"}:
        raise ValueError(f"Change is outside the ImgBot auto-merge scope: {path!r}")
    if git("rev-parse", f"{base}:{path}") != git("rev-parse", f"{current}:{path}"):
        raise ValueError(f"Image changed on main since this pull request branched: {path!r}")
    from_size, *original = image(base, path)
    to_size, *optimized = image(head, path)
    if not (to_size < from_size and optimized == original):
        raise ValueError(f"Expected a smaller image with identical pixels and color profile: {path!r}")
    print(f"{path}: saved {from_size - to_size:,} bytes")
