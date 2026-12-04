"""Local inference profiles admitted for the 32k Harbor comparison."""

import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
QWEN_PROFILE = "qwen38-27b-ranalayout-32k-temp06-dflash3-fit2304-dio"
INKLING_PROFILE = "inkling2-mini-b12966-32k-q8kv-fit1536"
MODEL_PROFILES = (QWEN_PROFILE, INKLING_PROFILE)


def model_name(profile):
    if profile not in MODEL_PROFILES:
        raise ValueError(f"Unsupported Harbor model profile: {profile}")
    return json.loads((LAB / "configs/servers.json").read_bytes())[profile]["artifact"][
        "id"
    ]
