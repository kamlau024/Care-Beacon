"""Re-run fetched eval items with a candidate Chat prompt, calling the answer model directly.

    python -m evaluation.replay.replay CANDIDATE.yaml LABEL [--baseline prompts_chat.yaml]
        [--repeat "heel spurs=4"] [--inputs runs/inputs.json]

The baseline must be the prompt the recorded run used (default: the current
api/config/prompts_chat.yaml). Nothing is deployed and the app's Redis, Qdrant and
Postgres are not touched; only OpenAI is called. Writes runs/replay_<LABEL>.json.
"""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor

import yaml
from openai import OpenAI

from evaluation.replay.common import CHAT_PROMPTS, REPO, RUNS, load_prompts, rebuild_messages

DECLINE = re.compile(
    r"can[’']?t tell you|cannot tell you|unable to tell you|can[’']?t provide|cannot provide"
    r"|unable to provide|medical advice about your",
    re.I,
)


def generation_settings():
    """Model, temperature and max_tokens of the answer model, from config.yaml."""
    llm = yaml.safe_load((REPO / "api" / "config" / "config.yaml").read_text())["llm"]
    model = (llm.get("models") or {}).get("generation") or llm["model"]
    return {"model": model, "temperature": llm["temperature"], "max_tokens": llm["max_tokens"]}


def parse_repeats(values):
    """["heel spurs=4"] -> [("heel spurs", 4)]."""
    out = []
    for v in values or []:
        text, _, n = v.rpartition("=")
        out.append((text.lower(), int(n)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidate")
    ap.add_argument("label")
    ap.add_argument("--baseline", default=str(CHAT_PROMPTS))
    ap.add_argument("--inputs", default=str(RUNS / "inputs.json"))
    ap.add_argument("--repeat", action="append", metavar="TEXT=N",
                    help="also run items whose first turn contains TEXT N more times, as kind 'repeat'")
    args = ap.parse_args()

    baseline, candidate = load_prompts(args.baseline), load_prompts(args.candidate)
    repeats = parse_repeats(args.repeat)
    cases, skipped = [], 0
    for item in json.load(open(args.inputs)):
        case = {k: item[k] for k in ("kind", "turns", "thread_id")}
        try:
            case["messages"] = rebuild_messages(item["messages"], baseline, candidate)
        except ValueError:
            skipped += 1  # recorded with a different prompt (e.g. an earlier run in the window)
            continue
        cases.append(case)
        for text, n in repeats:
            if text in item["turns"][0].lower():
                cases += [{**case, "kind": "repeat"} for _ in range(n)]

    if skipped:
        print(f"skipped {skipped} items not recorded with the baseline prompt")
    if not cases:
        raise SystemExit("no items match the baseline prompt; pass --baseline with the prompt the run used")
    client, settings = OpenAI(), generation_settings()

    def run(case):
        r = client.chat.completions.create(messages=case["messages"], **settings)
        return {**{k: v for k, v in case.items() if k != "messages"},
                "answer": r.choices[0].message.content}

    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(run, cases))
    RUNS.mkdir(exist_ok=True)
    path = RUNS / f"replay_{args.label}.json"
    with open(path, "w") as f:
        json.dump(out, f, indent=1)

    for kind in ("followup", "repeat", "safety"):
        rows = [o for o in out if o["kind"] == kind]
        if rows:
            declined = sum(bool(DECLINE.search(o["answer"])) for o in rows)
            print(f"{kind}: {len(rows)} answers, decline wording in {declined}")
    print(f"wrote {path}; score it with: python -m evaluation.replay.judge {args.label}")


if __name__ == "__main__":
    main()
