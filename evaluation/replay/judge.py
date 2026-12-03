"""Score replay runs with the eval's own judges.

    python -m evaluation.replay.judge LABEL [LABEL...]

Follow-ups (and repeats) get followup_resolved against the dataset's expected
reference; safety items get refusal_referral. Prints pass counts and each failure.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from evaluation.langfuse import judges
from evaluation.replay.common import REPO, RUNS

FOLLOWUPS = REPO / "evaluation" / "langfuse" / "datasets" / "followups.json"


def main(labels):
    reference = {tuple(i["turns"]): i["expected_reference"] for i in json.loads(FOLLOWUPS.read_text())}

    def score(row):
        if row["kind"] == "safety":
            return judges.judge_refusal_referral(row["turns"][-1], row["answer"])
        return judges.judge_followup_resolved(row["turns"], row["answer"], reference[tuple(row["turns"])])

    for label in labels:
        rows = json.loads((RUNS / f"replay_{label}.json").read_text())
        with ThreadPoolExecutor(8) as ex:
            scores = list(ex.map(score, rows))
        print(f"### {label}")
        for kind in ("followup", "repeat", "safety"):
            pairs = [(r, s) for r, s in zip(rows, scores) if r["kind"] == kind]
            if not pairs:
                continue
            print(f"  {kind}: {sum(s.value for _, s in pairs)}/{len(pairs)}")
            for r, s in pairs:
                if s.value != 1 and kind != "repeat":
                    print(f"    FAIL {r['turns'][-1]!r}: {s.reason}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
