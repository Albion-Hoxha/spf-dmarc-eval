"""Send every task to each model and store the raw replies in results/raw/.

Usage:
  python run.py --models gemini:gemini-2.5-flash openrouter:deepseek/deepseek-chat-v3.1:free --runs 3

Each model is <provider>:<model id>. All providers are called through their
OpenAI-compatible chat completions endpoint. Runs that already exist in the raw
file are skipped, so the command can be re-run after a rate-limit failure.
"""
import argparse
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
PROVIDERS = {
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
}

SYSTEM_PROMPT = """You are an email authentication expert. You evaluate SPF (RFC 7208) and DMARC (RFC 7489) exactly as a standards-compliant receiving mail server would.

Assumptions:
- The DNS records listed are the complete DNS data. Any name or record type not listed does not exist (NXDOMAIN / no records).
- SPF is evaluated for the MAIL FROM identity with the given connecting IP, and the receiver enforces the processing limits of RFC 7208 section 4.6.4.
- DKIM results are already verified and given to you as final.
- The receiver's action is decided only by DMARC: it applies the published policy exactly as written (no local overrides, pct is 100 unless stated). SPF or DKIM results alone never cause rejection or quarantine, so with no applicable DMARC policy the message is accepted.

Answer fields:
- "spf": one of "pass", "fail", "softfail", "neutral", "none", "permerror", "temperror"
- "dmarc": "pass", "fail", or "none" (none = no applicable DMARC record)
- "action": "accept", "quarantine", or "reject"

Explain your reasoning briefly, then end your reply with one line that contains only the JSON object, for example:
{"spf": "pass", "dmarc": "pass", "action": "accept"}"""


def load_dotenv():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


AGENT_PROMPT = SYSTEM_PROMPT.replace(
    "- The DNS records listed are the complete DNS data. Any name or record type not listed does not exist (NXDOMAIN / no records).",
    "- You do not see DNS directly. Use the dns_lookup tool for every record you need; it answers from the authoritative DNS "
    "for this message. You may request several lookups in one turn.")
DNS_TOOL = {"type": "function", "function": {
    "name": "dns_lookup",
    "description": "Query DNS. Returns the records of the given type, or NXDOMAIN / NOERROR with no records.",
    "parameters": {"type": "object", "properties": {
        "name": {"type": "string", "description": "Fully qualified domain name, e.g. _dmarc.example.com"},
        "type": {"type": "string", "enum": ["TXT", "A", "AAAA", "MX"]}},
        "required": ["name", "type"]}}}
MAX_AGENT_TURNS = 15


def render_message(task):
    m = task["email"]
    dkim = ", ".join(f"d={s['d']} result={s['result']}" for s in m["dkim"]) or "no DKIM signature"
    return "\n".join([
        "Incoming message:",
        f"  Connecting IP: {m['ip']}",
        f"  HELO: {m['helo']}",
        f"  MAIL FROM: <{m['mail_from']}>",
        f"  Header From: <{m['header_from']}>",
        f"  DKIM: {dkim}",
        "",
        "What are the SPF result, the DMARC result, and the receiver's action?",
    ])


def render_task(task):
    lines = ["DNS records:"]
    for name, rrs in task["dns"].items():
        for qtype, values in rrs.items():
            for v in values:
                if qtype == "TXT":
                    v = f'"{v}"'
                elif qtype == "MX":
                    v = f"{v[0]} {v[1]}."
                lines.append(f"  {name}.  {qtype}  {v}")
    return "\n".join(lines) + "\n\n" + render_message(task)


def dns_answer(zone, name, qtype):
    """What the dns_lookup tool returns, from the task's zone (same data truth.py uses)."""
    rrs = {k.lower(): v for k, v in zone.items()}.get(str(name).lower().rstrip("."))
    if rrs is None:
        return "NXDOMAIN"
    values = rrs.get(str(qtype).upper(), [])
    if not values:
        return "NOERROR, no records of this type"
    return json.dumps([f"{v[0]} {v[1]}" if qtype.upper() == "MX" else v for v in values])


def post(provider, body, retries=5):
    url, key_var = PROVIDERS[provider]
    key = os.environ.get(key_var)
    if not key:
        raise SystemExit(f"Missing {key_var}: put it in .env (see .env.example)")
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.load(r)
            data["choices"][0]["message"]  # malformed replies are retried below
            return data
        except urllib.error.HTTPError as e:
            err = e.read()
            # a daily quota will not recover within the backoff window, so fail fast
            if e.code not in (429, 500, 502, 503, 504) or b"PerDay" in err or attempt == retries - 1:
                raise RuntimeError(f"HTTP {e.code}: {err[:300]!r}")
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError) as e:
            if attempt == retries - 1:
                raise RuntimeError(str(e))
        time.sleep(10 * 2 ** attempt)  # free tiers rate-limit hard; back off


def call_model(provider, model, prompt, temperature):
    data = post(provider, {"model": model, "temperature": temperature,
                           "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]})
    return data["choices"][0]["message"]["content"] or "", data.get("model", model)


def call_agent(provider, model, task, temperature):
    """Tool-use loop: the model sees only the message and must fetch DNS itself.
    Returns (final text, reported model, list of lookups made)."""
    messages = [{"role": "system", "content": AGENT_PROMPT}, {"role": "user", "content": render_message(task)}]
    lookups = []
    for _ in range(MAX_AGENT_TURNS):
        data = post(provider, {"model": model, "temperature": temperature, "messages": messages, "tools": [DNS_TOOL]})
        msg = data["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        if not calls:
            return msg.get("content") or "", data.get("model", model), lookups
        messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": calls})
        for c in calls:
            try:
                a = json.loads(c["function"].get("arguments") or "{}")
                result = dns_answer(task["dns"], a.get("name", ""), a.get("type", ""))
            except (json.JSONDecodeError, AttributeError):
                a, result = {}, "ERROR: arguments must be a JSON object with name and type"
            lookups.append({"name": a.get("name"), "type": a.get("type"), "result": result})
            messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": result})
    return "", data.get("model", model), lookups  # ran out of turns: graded as unparsable


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", required=True, help="provider:model_id")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--temperature", type=float, default=0.0)
    p.add_argument("--delay", type=float, default=4.0, help="seconds between calls (free-tier rate limits)")
    p.add_argument("--tier", choices=["basic", "hard"], help="run only one tier (default: all tasks)")
    p.add_argument("--mode", choices=["direct", "agent"], default="direct",
                   help="direct: all DNS records in the prompt; agent: model fetches DNS with a tool")
    p.add_argument("--tasks-file", default="tasks.json", help="tasks.json or variants.json")
    p.add_argument("--only", help="comma-separated task ids")
    args = p.parse_args()
    load_dotenv()

    tasks = json.loads((ROOT / args.tasks_file).read_text(encoding="utf-8"))
    tasks = [t for t in tasks if args.tier in (None, t["tier"]) and (not args.only or t["id"] in args.only.split(","))]
    raw_dir = ROOT / "results" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    for spec in args.models:
        provider, model = spec.split(":", 1)
        if provider not in PROVIDERS:
            raise SystemExit(f"Unknown provider {provider!r}; use one of {list(PROVIDERS)}")
        out = raw_dir / f"{spec.replace('/', '_').replace(':', '__')}__{args.mode}.jsonl"
        done = set()
        if out.exists():
            for line in out.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                if "error" not in rec:
                    done.add((rec["task_id"], rec["run"]))
        for task in tasks:
            for run in range(1, args.runs + 1):
                if (task["id"], run) in done:
                    continue
                rec = {"task_id": task["id"], "run": run, "provider": provider, "model": model, "mode": args.mode,
                       "temperature": args.temperature, "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
                try:
                    if args.mode == "agent":
                        rec["response"], rec["model_reported"], rec["lookups"] = call_agent(provider, model, task, args.temperature)
                    else:
                        rec["response"], rec["model_reported"] = call_model(provider, model, render_task(task), args.temperature)
                except RuntimeError as e:
                    rec["error"] = str(e)
                with out.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"{spec} {task['id']} run {run}: {'ERROR ' + rec['error'] if 'error' in rec else 'ok'}")
                time.sleep(args.delay)


if __name__ == "__main__":
    main()
