"""Fetch eval items, with the exact messages the answer model got, from Langfuse.

    python -m evaluation.replay.fetch --since 2026-12-01T17:30:00Z --until 2026-12-02T00:00:00Z

For each followup_resolved and refusal_referral score in the window, this finds the
experiment item (turns, answer, thread id) and the last `answer` generation in that
thread's session, whose input is the [system, user] messages sent to the model.
"""

import argparse
import json

from evaluation.replay.common import KINDS, RUNS, langfuse_get


def _parsed(value):
    return json.loads(value) if isinstance(value, str) else value


def experiment_item(trace_id, since, until):
    """(input, output) of the experiment-item-task observation in a trace."""
    obs = langfuse_get("/api/public/v2/observations", traceId=trace_id, fields="core,basic,io",
                       fromStartTime=since, toStartTime=until)["data"]
    for o in obs:
        if o.get("name") == "experiment-item-task":
            return _parsed(o["input"]), _parsed(o["output"])
    return None, None


def answer_messages(thread_id, since, until):
    """Input of the last answer generation in a chat thread's session, or None."""
    obs = langfuse_get("/api/public/v2/observations", sessionId=thread_id, type="GENERATION",
                       name="answer", fields="core,basic,io",
                       fromStartTime=since, toStartTime=until)["data"]
    if not obs:
        return None
    return _parsed(max(obs, key=lambda o: o["startTime"]).get("input"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", required=True, help="ISO time, start of the eval run")
    ap.add_argument("--until", required=True, help="ISO time, after the eval run ended")
    ap.add_argument("--score", action="append", choices=sorted(KINDS),
                    help="score names to fetch (default: both)")
    ap.add_argument("--out", default=str(RUNS / "inputs.json"))
    args = ap.parse_args()

    items, seen = [], set()
    for name in args.score or sorted(KINDS):
        scores = langfuse_get("/api/public/v3/scores", name=name, fields="core,details,subject",
                              fromTimestamp=args.since, toTimestamp=args.until, limit=100)["data"]
        for s in sorted(scores, key=lambda s: s["timestamp"]):
            trace_id = s["subject"]["traceId"]
            if trace_id in seen:
                continue
            seen.add(trace_id)
            inp, out = experiment_item(trace_id, args.since, args.until)
            if not out or not out.get("thread_id"):
                print(f"skip {trace_id}: no experiment item with a thread id")
                continue
            messages = answer_messages(out["thread_id"], args.since, args.until)
            if not messages:
                print(f"skip {trace_id}: no answer generation for thread {out['thread_id']}")
                continue
            items.append({"kind": KINDS[name], "score": s["value"], "turns": inp["turns"],
                          "answer": out.get("answer"), "thread_id": out["thread_id"],
                          "messages": messages})
            print(f"{KINDS[name]:8} {s['value']} {inp['turns'][-1][:70]!r}", flush=True)

    RUNS.mkdir(exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(items, f, indent=1)
    print(f"wrote {len(items)} items to {args.out}")


if __name__ == "__main__":
    main()
