"""Compare the submitted CLI with independent continuations inside a disposable verifier."""

import json
import subprocess
import sys
from pathlib import Path


def main():
    cases = json.loads(sys.argv[1])
    print(json.dumps(dict(source_bytes=Path("gpt2.c").stat().st_size)))
    subprocess.run(["gcc", "-O3", "/app/gpt2.c", "-lm"], check=True, timeout=30)
    for case in cases:
        prompt = case["prompt"]
        expected = case["text"].encode()
        try:
            run = subprocess.run(
                ["./a.out", "gpt2-124M.ckpt", "vocab.bpe", prompt],
                capture_output=True,
                timeout=90,
            )
        except subprocess.TimeoutExpired:
            print(json.dumps(dict(prompt=prompt, timeout=True)), flush=True)
            break
        output = run.stdout
        forms = {"continuation": expected, "echo": prompt.encode() + expected}
        match = next(
            (key for key, value in forms.items() if output in (value, value + b"\n")),
            None,
        )
        print(
            json.dumps(
                dict(
                    prompt=prompt,
                    exit=run.returncode,
                    match=match,
                    output=output[:360].decode(errors="replace"),
                )
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
