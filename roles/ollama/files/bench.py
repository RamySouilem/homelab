#!/usr/bin/env python3
"""Compare small Ollama models on the job the offline assistant will do.

Each model gets the same five questions, each with four short passages to
answer from, like the real assistant will send. The script measures how long
the first word and the full answer take, and checks which passages the
answer cites. The answers go into a Markdown file, to judge by eye.

    ./bench.py --pull          download missing models, then test them all
    ./bench.py --models NAME   test only this model (repeatable)

Needs only Python's standard library. The passages are written for this test,
not copied from iFixit.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

MODELS = [
    "LiquidAI/lfm2.5-1.2b-instruct:q4_k_m",
    "qwen3.5:0.8b-q8_0",
    "qwen3.5:2b-q4_K_M",
    "granite4.1:3b",
]

# Memory that must stay free on top of the model's own size.
HEADROOM_MIB = 900

SYSTEM = (
    "You answer questions from an offline library. Use only the numbered passages. "
    "Cite the passages you use, like [1]. If the passages don't contain the answer, "
    "say you don't know. Be brief, and answer in the language of the question."
)

PASSAGES = {
    "phone_battery": (
        "Phone battery replacement: opening",
        "Turn the phone off and let the battery drain below 25 percent first, because a charged "
        "lithium-ion battery can catch fire if it is pierced. Remove the two pentalobe screws next to "
        "the charging port. Warm the lower edge of the screen for about a minute to soften the "
        "adhesive, then lift it with a suction cup and slide an opening pick into the gap. Do not push "
        "the pick in further than 3 millimetres, or you may damage the cables. Open the screen from the "
        "left side, like a book, because the display cables run along the right edge. Disconnect the "
        "battery connector before any other cable.",
    ),
    "phone_adhesive": (
        "Phone battery replacement: adhesive strips",
        "The battery is held by stretch-release adhesive strips. Peel the end of each strip away from "
        "the battery and pull it slowly at a low angle, keeping it flat and free of wrinkles. If a "
        "strip breaks, apply a few drops of isopropyl alcohol of at least 90 percent under the edge of "
        "the battery, wait two minutes, and lift the battery with a plastic card. Never use a metal "
        "tool, and never bend the battery. Fit new strips before installing the new battery, and "
        "calibrate it by charging it to 100 percent and keeping it on the charger for two more hours.",
    ),
    "laptop_heat": (
        "Laptop overheating: fan and thermal paste",
        "A laptop that gets hot, runs its fan loudly or shuts down under load usually has a dusty "
        "heatsink or dried-out thermal paste. Unplug the charger, remove the bottom cover and "
        "disconnect the battery. Hold the fan still and blow the dust out of the fins with compressed "
        "air. If that is not enough, loosen the heatsink screws in the numbered order, clean the old "
        "paste off with isopropyl alcohol, and put a drop the size of a grain of rice on the processor. "
        "Tighten the screws in the numbered order, a little at a time. Replace the paste every three to "
        "five years.",
    ),
    "laptop_swollen": (
        "Laptop battery: swelling",
        "A trackpad that no longer clicks or a bottom cover that bulges can mean the battery is "
        "swollen. Stop using the laptop and unplug the charger at once. Do not press on the battery, "
        "puncture it or put it in household waste. Remove it with plastic tools only, place it in a "
        "metal container with sand, and take it to a battery recycling point. A battery that has "
        "swollen can't be repaired. Replace it even if the laptop still runs normally.",
    ),
    "washer_drain": (
        "Washing machine: water does not drain",
        "When water stays in the drum, the drain filter is the most common cause. Switch the machine "
        "off at the wall. Open the small flap at the bottom front, put a shallow tray under it and "
        "release the water through the emergency hose. Unscrew the filter anticlockwise, remove coins, "
        "hair and lint, and check that the pump wheel behind it turns freely. If the filter is clean, "
        "look for a kink in the drain hose, then test the pump, which should measure between 10 and 20 "
        "ohms on most models. Clean the filter every three months.",
    ),
    "controller_drift": (
        "Game controller: stick drift",
        "Stick drift means the character moves when nobody touches the stick. First update the "
        "controller's software and reset it. Then blow compressed air around the base of the stick "
        "while moving it in circles. If the drift returns, the sensor inside the stick module is worn. "
        "Replacing the module needs a soldering iron, because it is attached to the board by 14 "
        "pins. Hall effect modules use magnets instead of contacts, so they do not wear out the same "
        "way, but they must be calibrated after installation.",
    ),
    "bike_brake": (
        "Bicycle: squealing disc brakes",
        "Squealing disc brakes are usually contaminated with oil. Remove the wheel, wipe the disc with "
        "isopropyl alcohol and a clean cloth, and do not touch the braking surface afterwards. Lightly "
        "sand the pads. If they have absorbed oil, replace them, because it can't be removed. Pads "
        "should also be replaced when less than 1 millimetre of material is left. Bed in new pads with "
        "about 20 firm stops from a moderate speed, without locking the wheel.",
    ),
}

# The passages for each question are in the order the model sees them. Each
# question starts with a different one: Ollama reuses the part of a prompt it
# has just read, which would make the later questions look faster than they are.
QUESTIONS = [
    {
        "q": "my laptop gets super hot and sounds like a plane, what do i do?",
        "passages": ["laptop_swollen", "laptop_heat", "washer_drain", "phone_battery"],
        "expect": "laptop_heat",
    },
    {
        "q": "One of the sticky strips under my phone battery snapped. How do I get the battery out now?",
        "passages": ["phone_battery", "controller_drift", "phone_adhesive", "laptop_swollen"],
        "expect": "phone_adhesive",
    },
    {
        "q": "Ma machine à laver ne vidange plus, que dois-je vérifier en premier ?",
        "passages": ["washer_drain", "bike_brake", "laptop_heat", "controller_drift"],
        "expect": "washer_drain",
    },
    {
        "q": "Can I fix controller stick drift without soldering?",
        "passages": ["controller_drift", "laptop_heat", "bike_brake", "phone_adhesive"],
        "expect": "controller_drift",
    },
    {
        "q": "How do I replace the water pump on a 2009 Renault Clio?",
        "passages": ["bike_brake", "washer_drain", "phone_battery", "laptop_heat"],
        "expect": None,  # nothing here answers it: the model should say so
    },
]


class BenchError(Exception):
    """A problem with one model; the others can still be tested."""


def call(base, path, body=None, timeout=1800):
    """Send a request to Ollama and yield each JSON line of the reply."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(base + path, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            for line in reply:
                if line.strip():
                    message = json.loads(line)
                    if "error" in message:
                        raise BenchError(message["error"])
                    yield message
    except urllib.error.HTTPError as error:
        raise BenchError(f"HTTP {error.code}: {error.read().decode(errors='replace')}") from error
    except OSError as error:
        raise BenchError(f"connection to Ollama failed: {error}") from error


def installed_models(base):
    """Map each installed model's name to its size in MiB."""
    tags = next(call(base, "/api/tags"))
    return {m["name"].lower(): m["size"] / 2**20 for m in tags["models"]}


def pull(base, model):
    print(f"Downloading {model} ...", flush=True)
    last_step = None
    for update in call(base, "/api/pull", {"model": model}):
        total, done = update.get("total"), update.get("completed", 0)
        if total and total > 50 * 2**20:
            step = 10 * (10 * done // total)
            if step != last_step:
                print(f"  {step}% of {total / 1e9:.1f} GB", flush=True)
                last_step = step


def available_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024
    raise RuntimeError("no MemAvailable in /proc/meminfo")


def build_prompt(question):
    passages = [
        "[{}] {}\n{}".format(number, *PASSAGES[key])
        for number, key in enumerate(question["passages"], 1)
    ]
    return "Passages:\n\n" + "\n\n".join(passages) + f"\n\nQuestion: {question['q']}"


def ask(base, model, question, options, thinks):
    """Ask one question; return the answer and its timings."""
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": build_prompt(question)},
        ],
        "options": options,
    }
    if thinks:
        body["think"] = False  # reasoning first would multiply the wait
    start = time.monotonic()
    first_word = None
    text = []
    final = None
    for part in call(base, "/api/chat", body):
        content = part.get("message", {}).get("content", "")
        if content and first_word is None:
            first_word = time.monotonic() - start
        text.append(content)
        if part.get("done"):
            final = part
    if final is None:
        raise BenchError("the answer stopped halfway (out of memory? check: sudo docker logs ollama)")
    total = time.monotonic() - start
    return {
        "answer": "".join(text).strip(),
        "first_word": first_word if first_word is not None else total,
        "total": total,
        "read_tokens": final.get("prompt_eval_count", 0),
        "read_rate": rate(final, "prompt_eval"),
        "write_tokens": final.get("eval_count", 0),
        "write_rate": rate(final, "eval"),
        "cut_off": final.get("done_reason") == "length",
    }


def rate(final, kind):
    duration = final.get(f"{kind}_duration", 0) / 1e9
    return final.get(f"{kind}_count", 0) / duration if duration else 0.0


def check_citations(question, answer):
    """Compare the passages an answer cites with the one it should cite."""
    cited = set()
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer):
        cited.update(int(number) for number in group.split(","))
    if question["expect"] is None:
        return "check by eye"  # should say it doesn't know
    right = question["passages"].index(question["expect"]) + 1
    if right not in cited:
        return "no citation" if not cited else "wrong passage"
    return "right" if cited == {right} else "right, plus others"


def bench_model(base, model, options):
    """Load one model, ask it everything, unload it. Returns its results."""
    size = installed_models(base).get(model.lower())
    if size is None:
        raise BenchError("not downloaded (use --pull)")
    needed, available = size + HEADROOM_MIB, available_mib()
    if available < needed:
        raise BenchError(
            f"needs about {needed:.0f} MiB of free memory, only {available:.0f} available. "
            "Stop Minecraft for the test, or skip this model."
        )
    info = next(call(base, "/api/show", {"model": model}))
    thinks = "thinking" in info.get("capabilities", [])
    try:
        start = time.monotonic()
        for _ in call(base, "/api/generate", {"model": model, "options": options}):
            pass
        load = time.monotonic() - start
        running = next(call(base, "/api/ps"))["models"]
        memory = running[0]["size"] / 2**20 if running else 0
        print(f"  loaded in {load:.0f} s, {memory:.0f} MiB", flush=True)
        rows = []
        for number, question in enumerate(QUESTIONS, 1):
            row = ask(base, model, question, options, thinks)
            row["citations"] = check_citations(question, row["answer"])
            rows.append(row)
            print(
                f"  question {number}: first word {row['first_word']:.0f} s, "
                f"done {row['total']:.0f} s, {row['write_rate']:.1f} tokens/s, "
                f"citations: {row['citations']}",
                flush=True,
            )
        return {"model": model, "load": load, "memory": memory, "rows": rows}
    finally:
        # Free the memory for the next model, also after an error or Ctrl+C.
        try:
            for _ in call(base, "/api/generate", {"model": model, "keep_alive": 0}, timeout=60):
                pass
        except BenchError as error:
            print(f"  could not unload {model}: {error}", file=sys.stderr)


def mean(rows, key):
    return sum(row[key] for row in rows) / len(rows)


def summary(results):
    lines = [
        "| Model | Memory (MiB) | Load (s) | Reads (tokens/s) | Writes (tokens/s) "
        "| First word (s) | Full answer (s) | Right passage cited |",
        "|---|---|---|---|---|---|---|---|",
    ]
    answerable = sum(question["expect"] is not None for question in QUESTIONS)
    for result in results:
        rows = result["rows"]
        right = sum(row["citations"].startswith("right") for row in rows)
        lines.append(
            f"| {result['model']} | {result['memory']:.0f} | {result['load']:.0f} "
            f"| {mean(rows, 'read_rate'):.0f} | {mean(rows, 'write_rate'):.1f} "
            f"| {mean(rows, 'first_word'):.0f} | {mean(rows, 'total'):.0f} "
            f"| {right} of {answerable} |"
        )
    return "\n".join(lines)


def report(results, options):
    parts = [
        f"# Model speed test, {datetime.now():%Y-%m-%d %H:%M}",
        "Averages over the questions. Settings: "
        + ", ".join(f"{key} {value}" for key, value in options.items())
        + ".",
        summary(results),
    ]
    for number, question in enumerate(QUESTIONS):
        expected = question["expect"]
        parts.append(f"## {question['q']}")
        parts.append(
            f"Should use [{question['passages'].index(expected) + 1}] {PASSAGES[expected][0]}."
            if expected
            else "Not in the passages, so the model should say it doesn't know."
        )
        for result in results:
            row = result["rows"][number]
            cut_off = ", cut off at the length limit" if row["cut_off"] else ""
            parts.append(
                f"**{result['model']}** ({row['total']:.0f} s, read {row['read_tokens']} and wrote "
                f"{row['write_tokens']} tokens{cut_off}; citations: {row['citations']})"
            )
            parts.append("\n".join("> " + line for line in row["answer"].splitlines()) or "> (empty)")
    return "\n\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Compare small Ollama models on this machine.")
    parser.add_argument("--models", action="append", metavar="NAME", help="test only this model (repeatable)")
    parser.add_argument("--pull", action="store_true", help="download missing models first")
    parser.add_argument("--url", default="http://127.0.0.1:11434", help="Ollama's address")
    parser.add_argument("--context", type=int, default=4096, help="context size in tokens")
    parser.add_argument("--max-tokens", type=int, default=250, help="longest answer, in tokens")
    parser.add_argument("--threads", type=int, help="CPU threads (default: Ollama decides)")
    args = parser.parse_args()

    options = {"num_ctx": args.context, "num_predict": args.max_tokens, "temperature": 0, "seed": 1}
    if args.threads:
        options["num_thread"] = args.threads

    try:
        installed_models(args.url)
    except BenchError as error:
        sys.exit(f"Can't reach Ollama at {args.url}: {error}")

    output = Path(f"bench-{datetime.now():%Y-%m-%d-%H%M}.md")
    results, failed = [], []
    for model in args.models or MODELS:
        print(f"\n{model}", flush=True)
        try:
            if args.pull and model.lower() not in installed_models(args.url):
                pull(args.url, model)
            results.append(bench_model(args.url, model, options))
        except BenchError as error:
            print(f"  skipped: {error}", flush=True)
            failed.append(model)
            continue
        output.write_text(report(results, options))  # keep what's done so far

    if results:
        print(f"\n{summary(results)}\n\nAnswers: {output.resolve()}")
    if failed:
        sys.exit(f"Not tested: {', '.join(failed)}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
