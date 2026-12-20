"""Bounded PNG observations for Worker and pi. Only isolated processes decode."""

import base64
import hashlib
import json
import re
import struct
import time
import zlib

from harness_lab.context.observations import ObservationHistory
from harness_lab.inference.preloop import MissingHistoricalThinking
from harness_lab.runtime.sandbox import write_json
from harness_lab.tools import read_file
from harness_lab.tools.arguments import load_arguments

EDGE = 768
NAME = "view_image"
TOOL = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Inspect one workspace PNG visually. Use alone. Up to 16 MiB and 8 megapixels, "
            "scaled to fit 768 x 768 on white. Only the latest successful view is attached "
            "until context reset or masking."
        ),
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["path"],
            "properties": {
                "path": read_file.TOOL["function"]["parameters"]["properties"]["path"]
            },
        },
    },
}


def action(call, *, workdir="/workspace"):
    raw = call["function"]["arguments"]
    if not isinstance(raw, str) or len(raw.encode()) > 8192:
        raise ValueError("view_image arguments exceed 8192 bytes")
    value = load_arguments(raw)
    if not isinstance(value, dict) or value.keys() != {"path"}:
        raise ValueError("view_image requires only path")
    # A Harbor brief may name the physical working directory. Translate
    # only that exact prefix and leave traversal checks to the common reader.
    path = value["path"]
    if isinstance(path, str) and path.startswith(workdir + "/"):
        value["path"] = "/workspace" + path[len(workdir) :]
    arguments = {"path": read_file.validate(value)["path"]}
    return dict(
        tool=NAME,
        arguments=arguments,
        tool_call_id=call["id"],
        command=NAME + " " + json.dumps(arguments),
    )


def chunk(tag, data):
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data))
    )


def encode(result):
    """Create a metadata-free PNG from fixed-length RGB. Never forward input bytes."""
    w, h = result["size"]
    width, height = result["source_size"]
    digest = result["source_sha256"]
    if (
        any(type(n) is not int or n < 1 for n in (w, h, width, height))
        or max(w, h) > EDGE
        or width * height > 8_000_000
        or w > width
        or h > height
        or not isinstance(digest, str)
        or not re.fullmatch("[0-9a-f]{64}", digest)
        or type(result["source_bytes"]) is not int
        or not 0 < result["source_bytes"] <= read_file.MAX_FILE_BYTES
        or len(result["rgb"]) != 4 * w * h
    ):
        raise ValueError("Invalid container image bounds")
    rgb = base64.b64decode(result["rgb"], validate=True)
    if len(rgb) != w * h * 3:
        raise ValueError("Invalid RGB length")
    rows = b"".join(b"\0" + rgb[i : i + w * 3] for i in range(0, len(rgb), w * 3))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 1))
        + chunk(b"IEND", b"")
    )
    meta = {
        k: result[k] for k in ("source_size", "source_sha256", "source_bytes", "size")
    }
    meta.update(
        png_sha256=hashlib.sha256(png).hexdigest(),
        png_bytes=len(png),
        transform="RGB on white, fit within 768 x 768 using Lanczos, metadata stripped",
    )
    return meta, png


INSTRUCTION = (
    " Use view_image alone to see a workspace PNG, including one you create. "
    "Only the latest successful view remains attached until masking or context reset."
)


class ImageHistory(ObservationHistory):
    latest = None

    def record(self, message, command, *, plain_text=False):
        image = json.loads(message["content"]).get("image")
        super().record(message, command, plain_text=plain_text)
        if image:
            self.latest = (message["extra"]["observation_id"], image["png_sha256"])

    def wire(self, messages):
        items = super().wire(messages)
        if self.latest:
            identifier, digest = self.latest
            for message, item in zip(messages, items, strict=True):
                if (
                    message.get("extra", {}).get("observation_id") == identifier
                    and identifier not in self.masked
                    and item["role"] == "tool"
                ):
                    item["image_ref"] = {
                        "observation_id": identifier,
                        "png_sha256": digest,
                    }
        return items


def inspect(env, call, prefix, available, *, decoder=None):
    started = time.monotonic()
    args = call["arguments"]
    write_json(
        prefix.with_suffix(".request.json"),
        dict(
            mode="adapter-read",
            name=NAME,
            executed=False,
            arguments=args,
            tool_call_id=call["tool_call_id"],
            model_request=call.get("model_request"),
        ),
    )
    if available < 5:
        result = {"error": "Insufficient time for image view"}
    else:
        if decoder is None:
            result = env.remote(NAME, args, timeout=5)
        else:
            result = decoder(env.workspace, args)
    visible = dict(
        returncode=1,
        truncated=False,
    )
    if "error" in result:
        visible["output"] = str(result["error"])[:300]
    else:
        meta, png = encode(result)
        store = env.output / "images"
        store.mkdir(mode=0o700, exist_ok=True)
        path = store / (meta["png_sha256"] + ".png")
        if not path.exists():
            with path.open("xb") as f:
                f.write(png)
        visible.update(
            returncode=0,
            image=meta,
            output="PNG snapshot. Only the latest unmasked view in this context has pixels attached.",
        )
    visible["remaining_agent_seconds"] = max(
        0, round(env.agent_deadline - time.monotonic(), 1)
    )
    write_json(
        prefix.with_suffix(".result.json"),
        dict(
            ok=visible["returncode"] == 0,
            executed=False,
            read_only=True,
            cleanup_required=False,
            wall_seconds=time.monotonic() - started,
            visible=visible,
        ),
    )
    return visible


class ImageRequests:
    """Archive only identities. Expand the same attachment for counting and scoring."""

    def request_body(self, data):
        text = super().request_body(data)
        attached = [m for m in data.get("messages", []) if "image_ref" in m]
        if not attached:
            return text
        (message,) = attached
        digest = message["image_ref"]["png_sha256"]
        if message["role"] != "tool" or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid image reference")
        with (self.output / "images" / (digest + ".png")).open("rb") as f:
            png = f.read(2 * 1024 * 1024 + 1)
        if len(png) > 2 * 1024 * 1024 or hashlib.sha256(png).hexdigest() != digest:
            raise ValueError("Image attachment changed")
        item = dict(message)
        del item["image_ref"]
        item["content"] = [
            dict(type="text", text=message["content"]),
            dict(
                type="image_url",
                image_url={
                    "url": "data:image/png;base64,"
                    + base64.b64encode(png).decode("ascii")
                },
            ),
        ]
        return json.dumps(
            dict(data, messages=[item if m is message else m for m in data["messages"]])
        ).encode()

    def count_tokens(self, payload, phase, *, required_render=None):
        if not any("image_ref" in m for m in payload["messages"]):
            return super().count_tokens(payload, phase, required_render=required_render)
        prefix = f"context-{self.calls + 1:03d}.{phase}"
        if required_render is not None:
            rendered = self.context_post("apply-template", payload, prefix)
            if required_render not in rendered["prompt"]:
                raise MissingHistoricalThinking(
                    "Native assistant thinking turn missing"
                )
        tokens = self.context_post(
            "v1/chat/completions/input_tokens", payload, prefix
        ).get("input_tokens")
        if type(tokens) is not int or tokens < 1:
            raise ValueError("Missing multimodal prompt token count")
        return tokens
