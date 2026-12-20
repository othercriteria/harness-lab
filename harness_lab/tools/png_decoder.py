"""Decode untrusted PNG bytes only in the isolated decoder process."""


def decode_png(data):
    import base64
    import hashlib
    import io

    from PIL import Image

    with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
        if image.width * image.height > 8_000_000 or getattr(
            image, "is_animated", False
        ):
            raise ValueError("Expected one PNG frame of at most 8 megapixels")
        original = image.size
        rgba = image.convert("RGBA")
        view = Image.new("RGB", original, "white")
        view.paste(rgba, mask=rgba.getchannel("A"))
        view.thumbnail((768, 768), Image.Resampling.LANCZOS)
        return dict(
            source_sha256=hashlib.sha256(data).hexdigest(),
            source_size=original,
            source_bytes=len(data),
            size=view.size,
            rgb=base64.b64encode(view.tobytes()).decode("ascii"),
        )


if __name__ == "__main__":
    import json
    import resource
    import sys

    resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2560 * 1024, 2560 * 1024))
    sys.path.append(sys.argv[1])
    from PIL import Image

    try:
        result = decode_png(sys.stdin.buffer.read(16 * 1024 * 1024 + 1))
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        sys.exit(2)
    print(json.dumps(result))
