"""Score the raw replies in results/raw/ against the ground truth.

Writes results/scores.json (every graded reply) and results/summary.md (tables).
A reply is fully correct only if spf, dmarc and action all match. Replies with
no parsable final JSON count as wrong; API errors are excluded and reported.
Consistency: for each original task answered by a model in a mode, whether the
answers to the original and every variant answered were identical.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

from truth import evaluate

ROOT = Path(__file__).parent
FIELDS = ("spf", "dmarc", "action")


def parse_answer(text):
    """Last JSON object in the reply that has the three answer fields, lower-cased."""
    for candidate in reversed(re.findall(r"\{[^{}]*\}", text or "")):
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and all(isinstance(obj.get(f), str) for f in FIELDS):
            return {f: obj[f].strip().lower() for f in FIELDS}
    return None


def grade_reply(text, expected):
    """Parsed answer plus per-field and overall correctness for one reply."""
    ans = parse_answer(text)
    oks = {f + "_ok": ans is not None and ans[f] == expected[f] for f in FIELDS}
    return ans, oks, all(oks.values())


def write_transcripts(graded, by_id, replies):
    """One transcript per model and task: a failing trial if there is one, else the first trial."""
    from run import SYSTEM_PROMPT, render_task
    out = ROOT / "transcripts"
    chosen = {}
    for r in sorted(graded, key=lambda r: (r["all_ok"], r["run"])):
        if not r["is_variant"] and r["mode"] == "direct":
            chosen.setdefault((r["model"], r["task_id"]), r)
    for (model, task_id), r in chosen.items():
        folder = out / model.split(":")[1]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{task_id}.md").write_text(
            f"# {task_id} / {model} / trial {r['run']}\n\nResult: {'PASS' if r['all_ok'] else 'FAIL'}\n"
            f"Graded answer: {json.dumps(r['answer'])}\nExpected: {json.dumps(r['expected'])}\n"
            f"Why this task is hard: {by_id[task_id]['trap']}\n\n## System prompt\n\n{SYSTEM_PROMPT}\n\n"
            f"## User prompt\n\n{render_task(by_id[task_id])}\n\n## Model reply\n\n{replies[(model, 'direct', task_id, r['run'])]}\n",
            encoding="utf-8")


def load_tasks():
    tasks = json.loads((ROOT / "tasks.json").read_text(encoding="utf-8"))
    variants_file = ROOT / "variants.json"
    variants = json.loads(variants_file.read_text(encoding="utf-8")) if variants_file.exists() else []
    for t in tasks + variants:
        assert evaluate(t) == t["expected"], f"engine disagrees with expected answer on {t['id']}"
    return tasks, {t["id"]: t for t in tasks + variants}


def main():
    tasks, by_id = load_tasks()
    graded, failed, replies = [], set(), {}
    for path in sorted((ROOT / "results" / "raw").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            name, mode = f"{rec['provider']}:{rec['model']}", rec.get("mode", "direct")
            if "error" in rec:
                failed.add((name, mode, rec["task_id"], rec["run"]))
                continue
            task = by_id[rec["task_id"]]
            exp = task["expected"]
            ans, oks, all_ok = grade_reply(rec["response"], exp)
            replies[(name, mode, rec["task_id"], rec["run"])] = rec["response"]
            graded.append({"model": name, "mode": mode, "tier": task["tier"], "task_id": rec["task_id"],
                           "original": task.get("variant_of", task["id"]), "is_variant": "variant_of" in task,
                           "run": rec["run"], "answer": ans, "expected": exp, "lookups": len(rec.get("lookups", [])),
                           **oks, "all_ok": all_ok})

    # an API error only counts if that run never got a reply on a later retry
    answered = {(r["model"], r["mode"], r["task_id"], r["run"]) for r in graded}
    errors = defaultdict(int)
    for name, mode, task_id, run in failed - answered:
        errors[(name, mode)] += 1
    pct = lambda rows, key: 100 * sum(r[key] for r in rows) / len(rows)
    groups = defaultdict(list)
    for r in graded:
        if not r["is_variant"]:
            groups[(r["model"], r["mode"], r["tier"])].append(r)

    def pass_all(rows):
        """Tasks, trials per task (min-max), and tasks solved on every trial (pass^k)."""
        tasks = defaultdict(list)
        for r in rows:
            tasks[r["task_id"]].append(r["all_ok"])
        sizes = [len(v) for v in tasks.values()]
        return len(tasks), f"{min(sizes)}-{max(sizes)}", sum(all(v) for v in tasks.values())

    md = ["## Accuracy (original tasks)", "",
          "Pass rate is over all trials. pass^k counts tasks solved on every trial.", "",
          "| Model | Mode | Tier | Tasks | Trials per task | Pass rate | pass^k | SPF | DMARC | Action | Unparsable | Unanswered after API errors (model+mode, incl. variants) |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (m, mode, tier), rows in sorted(groups.items(), key=lambda kv: (kv[0][2], kv[0][1], -pct(kv[1], "all_ok"))):
        n, trials, solved = pass_all(rows)
        md.append(f"| {m} | {mode} | {tier} | {n} | {trials} | {pct(rows, 'all_ok'):.0f}% | {solved}/{n} | {pct(rows, 'spf_ok'):.0f}% | "
                  f"{pct(rows, 'dmarc_ok'):.0f}% | {pct(rows, 'action_ok'):.0f}% | "
                  f"{sum(r['answer'] is None for r in rows)} | {errors.get((m, mode), 0)} |")

    families = defaultdict(list)
    for r in graded:
        families[(r["model"], r["mode"], r["original"])].append(r)
    consistency = defaultdict(lambda: [0, 0, 0])  # families with variants, identical answers, all correct
    for (m, mode, _), rows in families.items():
        if any(r["is_variant"] for r in rows) and any(not r["is_variant"] for r in rows):
            c = consistency[(m, mode)]
            c[0] += 1
            c[1] += len({json.dumps(r["answer"], sort_keys=True) for r in rows}) == 1
            c[2] += all(r["all_ok"] for r in rows)
    if consistency:
        md += ["", "## Consistency (original + meaning-preserving variants)", "",
               "| Model | Mode | Task families | Same answer on every version | Correct on every version |", "|---|---|---|---|---|"]
        for (m, mode), (n, same, correct) in sorted(consistency.items()):
            md.append(f"| {m} | {mode} | {n} | {same}/{n} | {correct}/{n} |")

    md += ["", "## Per task (originals and variants, all models and modes)", "",
           "| Task | Fully correct | Most common wrong answer |", "|---|---|---|"]
    per_task = defaultdict(list)
    for r in graded:
        per_task[r["original"]].append(r)
    for t in tasks:
        rows = per_task.get(t["id"], [])
        if not rows:
            continue
        wrong = defaultdict(int)
        for r in rows:
            if not r["all_ok"]:
                wrong[json.dumps(r["answer"]) if r["answer"] else "unparsable"] += 1
        top = max(wrong, key=wrong.get) if wrong else "-"
        md.append(f"| {t['id']} | {sum(r['all_ok'] for r in rows)}/{len(rows)} | {top} |")

    (ROOT / "results" / "scores.json").write_text(json.dumps(graded, indent=1), encoding="utf-8")
    (ROOT / "results" / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    write_transcripts(graded, by_id, replies)
    print("\n".join(md))


if __name__ == "__main__":
    main()
