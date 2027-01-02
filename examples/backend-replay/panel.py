"""Build the inert chat inputs from the backend and projector study.

Run as a module from the checkout. PNG decoding uses the isolated ladder
reader. This program never starts a model or dispatches a proposed tool call.
"""

import argparse
import base64
import csv
import hashlib
import json
import struct
import tempfile
import zlib
from pathlib import Path

from harness_lab.runtime.ladder_images import Decoder
from harness_lab.runtime.sandbox import Runtime
from harness_lab.tools import vision

ROOT = Path(__file__).resolve().parents[2]
PROFILES = {
    "glimmer": "muse-glimmer-15-int4-b13494-32k-high-dflash7",
    "inkling": "inkling-iq4nl-b13171-32k-dspark-n7-fit3072",
}
READ = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": "Read the specified UTF-8 file.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}


def images(directory):
    decoder = Decoder(Runtime(), directory)
    red, blue = b"\xff\0\0" * 360, b"\0\0\xff" * 360
    files = {
        "board": (ROOT / "tasks/status-board-visual/public/board.png").read_bytes()
    }
    for name, row in (("red", red + blue), ("blue", blue + red), ("crop", blue)):
        files[name] = (
            b"\x89PNG\r\n\x1a\n"
            + vision.chunk(
                b"IHDR", struct.pack(">IIBBBBB", len(row) // 3, 720, 8, 2, 0, 0, 0)
            )
            + vision.chunk(b"IDAT", zlib.compress((b"\0" + row) * 720))
            + vision.chunk(b"IEND", b"")
        )
    result = {}
    for name, data in files.items():
        (directory / "sample.png").write_bytes(data)
        decoded = decoder(directory, {"path": "sample.png"})
        _, png = vision.encode(decoded)
        url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
        result[name] = {"type": "image_url", "image_url": {"url": url}}
    return result


def user(text):
    return {"role": "user", "content": text}


def history(name, path, content, call="call_1"):
    function = {"name": name, "arguments": json.dumps({"path": path})}
    return [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"type": "function", "id": call, "function": function}],
        },
        {"role": "tool", "tool_call_id": call, "content": content},
    ]


def shots(message, image=None):
    parts = [{"type": "text", "text": message}]
    if image:
        parts.append(image)
    return parts


def cases(profile, pictures):
    def payload(messages, tool, limit=512):
        return dict(
            model=profile["artifact"]["id"],
            messages=messages,
            seed=58401,
            stream=False,
            max_tokens=limit,
            cache_prompt=True,
            tools=[tool],
            **profile["sampling"],
        )

    log = (
        "Reference log for context.\n"
        + "".join(
            f"Item {i:04d} recorded a measurement of {i * 7 % 293} units in the control sample.\n"
            for i in range(480)
        )
        + "End of log.\n"
    )
    for size, prefix in (("short", ""), ("long", log)):
        msg = [
            user(
                prefix
                + "Read the file report.txt with read_file now, path exactly report.txt. After you read it, write a detailed 1500 word report explaining the methods, possible sources of bias and statistical tests for this experiment."
            )
        ]
        yield size + "-call", payload(msg, READ)
        for i in range(3):
            text = f"Batch {i}. The red group has 400 samples with an average of 14.5. The blue group has 350 with an average of 12.9."
            yield (
                size + "-text" + str(i),
                payload(msg + history("read_file", "report.txt", text), READ, 192),
            )
        if not pictures:
            continue

        def opened(image):
            return history("view_image", "sample.png", shots("Sample", image))

        msg = [
            user(
                prefix
                + "Open sample.png. Which color fills the LEFT half? Reply with a single color name."
            )
        ]
        for name in ("red", "blue"):
            yield size + "-" + name, payload(msg + opened(pictures[name]), vision.TOOL)
        msg = [
            user(
                prefix
                + "Open sample.png and write a detailed 1500 word accessibility assessment of the supplied dashboard. Include layout, contrast and potential improvements."
            )
        ]
        follow = [
            dict(role="assistant", content="I will describe the layout."),
            user("Please give the complete detailed report now."),
        ]
        for name, key in (
            ("view", "board"),
            ("retain", "board"),
            ("replace", "blue"),
            ("return", None),
        ):
            messages = msg + opened(pictures.get(key))
            if name != "view":
                messages += follow
            yield size + "-" + name, payload(messages, vision.TOOL, 192)
    if not pictures:
        return
    original = [
        user(
            log + "Inspect source.png. What color is its left half? Answer in one word."
        )
    ]
    red = dict(role="assistant", content="red")
    follow = [red, user("Confirm the left color, answer with one color only.")]
    visible = original + history(
        "view_image", "source.png", shots("Snapshot of source.png", pictures["red"])
    )
    yield "crop-red", payload(visible, vision.TOOL)
    yield "crop-retain-red", payload(visible + follow, vision.TOOL)
    prior = (
        original
        + history("view_image", "source.png", shots("Snapshot of source.png"))
        + follow
        + [red, user("Inspect crop.png. Name its color in one word.")]
    )
    for key in ("crop", None):
        turn = history(
            "view_image",
            "crop.png",
            shots("Snapshot of crop.png", pictures.get(key)),
            "call_2",
        )
        tail = (
            []
            if key
            else [
                dict(role="assistant", content="blue"),
                user("Images are gone. What is 6 times 7? Give only the number."),
            ]
        )
        yield (
            ("crop-blue" if key else "crop-text"),
            payload(prior + turn + tail, vision.TOOL),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=PROFILES)
    parser.add_argument("--vision", action="store_true")
    parser.add_argument("--write", type=Path, help="New directory for request JSON")
    args = parser.parse_args()
    profile = json.loads((ROOT / "configs/servers.json").read_bytes())[
        PROFILES[args.model]
    ]
    with tempfile.TemporaryDirectory() as tmp:
        pictures = images(Path(tmp)) if args.vision else {}
    with Path(__file__).with_name("inputs.csv").open() as source:
        expected = {
            row["key"]: row["sha256"]
            for row in csv.DictReader(source)
            if row["model"] == args.model
            and (
                args.vision
                or row["key"].endswith(("-call", "-text0", "-text1", "-text2"))
            )
        }
    payloads = {
        name: json.dumps(data, separators=(",", ":")).encode()
        for name, data in cases(profile, pictures)
    }
    actual = {key: hashlib.sha256(raw).hexdigest() for key, raw in payloads.items()}
    if actual != expected:
        raise SystemExit("Generated requests differ from the study inputs")
    if args.write:
        args.write.mkdir()
    for name, raw in payloads.items():
        print(actual[name], name)
        if args.write:
            (args.write / (name + ".json")).write_bytes(raw)


if __name__ == "__main__":
    main()
