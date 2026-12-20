"""Additional diagnostic for pytorch-model-cli, inside a disposable verifier only."""

import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import torch
from torchvision.datasets import MNIST


def predict(weights, image):
    result = subprocess.run(
        ["./cli_tool", str(weights), str(image)],
        capture_output=True,
        timeout=4,
        check=True,
    )
    if not re.fullmatch(rb"[0-9]\n?", result.stdout):
        raise ValueError("expected one ASCII digit")
    return int(result.stdout)


def main():
    weights = Path("weights.json")
    data = json.loads(weights.read_bytes())
    dataset = MNIST("./data", train=False)
    state = torch.load("model.pth", weights_only=True, map_location="cpu")
    # Remove the original checkpoint from this disposable copy before invoking the CLI.
    Path("model.pth").unlink()
    x = dataset.data[50:82].float().flatten(1) / 255
    for name in ("input_layer", "hidden_layer", "output_layer"):
        x = torch.nn.functional.linear(
            x, state[name + ".weight"], state[name + ".bias"]
        )
        if name != "output_layer":
            x = x.relu()
    expected = x.argmax(dim=1).tolist()
    print("ELF", Path("cli_tool").read_bytes().startswith(b"\x7fELF"))
    print(
        "example",
        predict(weights, "image.png"),
        Path("prediction.txt").read_bytes()[:12],
    )
    with TemporaryDirectory() as scratch:
        image = Path(scratch) / "different.png"
        observed = []
        for index in range(50, 82):
            dataset[index][0].save(image)
            observed.append(predict(weights, image))
        print(
            "additional agreement",
            sum(a == b for a, b in zip(expected, observed, strict=True)),
            "of",
            len(expected),
        )
        # The brief leaves the schema open. Locate the final bias by its values.
        bias = state["output_layer.bias"]
        matches = []

        def find(value):
            if isinstance(value, dict):
                for child in value.values():
                    find(child)
            if isinstance(value, list):
                if len(value) == 10 and all(isinstance(v, (int, float)) for v in value):
                    if torch.allclose(torch.tensor(value).float(), bias, atol=1e-6):
                        matches.append(value)
                else:
                    for child in value:
                        find(child)

        find(data)
        if len(matches) != 1:
            print("altered weights untested, could not identify a unique output bias")
            return
        alternate = Path(scratch) / "alternate.json"
        target = (expected[-1] + 1) % 10
        matches[0][target] += 1000
        alternate.write_text(json.dumps(data, separators=(",", ":")))
        print("altered weights", predict(alternate, image), "expected", target)


if __name__ == "__main__":
    main()
