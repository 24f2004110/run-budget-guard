from fastapi import FastAPI
from pydantic import BaseModel
from typing import Any, Dict, List
import json
import re

app = FastAPI()


class Step(BaseModel):
    step_number: int
    tool: str
    args: Dict[str, Any]
    tokens_used: int


class Request(BaseModel):
    budget_tokens: int
    steps: List[Step]


def normalize(obj):
    """
    Canonicalize args:
      - remove trace_id
      - sort keys
      - collapse whitespace in strings
    """
    if isinstance(obj, dict):
        return {
            k: normalize(v)
            for k, v in sorted(obj.items())
            if k != "trace_id"
        }

    if isinstance(obj, list):
        return [normalize(v) for v in obj]

    if isinstance(obj, str):
        return re.sub(r"\s+", " ", obj).strip()

    return obj


def signature(step):
    return (
        step.tool,
        json.dumps(normalize(step.args), sort_keys=True)
    )


@app.post("/")
def guard(req: Request):

    total = sum(s.tokens_used for s in req.steps)

    if total >= req.budget_tokens:
        return {
            "decision": "halt",
            "reason": f"Cumulative tokens_used ({total}) has reached the budget ({req.budget_tokens})."
        }

    # ----- 3 identical calls -----
    if len(req.steps) >= 3:
        last = signature(req.steps[-1])
        if (
            signature(req.steps[-2]) == last and
            signature(req.steps[-3]) == last
        ):
            return {
                "decision": "halt",
                "reason": "Same tool with identical arguments repeated three times."
            }

    # ----- ABABAB cycle -----
    if len(req.steps) >= 6:
        tail = req.steps[-6:]

        s0 = signature(tail[0])
        s1 = signature(tail[1])

        if (
            signature(tail[2]) == s0 and
            signature(tail[3]) == s1 and
            signature(tail[4]) == s0 and
            signature(tail[5]) == s1
        ):
            return {
                "decision": "halt",
                "reason": "Detected repeating two-step cycle."
            }

    return {
        "decision": "continue",
        "reason": "Budget available and no loop detected."
    }