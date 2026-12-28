import argparse
import hashlib
import json
import os
import signal
import subprocess
import time

import quantified

KINDS = ("admission", "violation")
WALL_MS = 250
ADDRESS_BYTES = 192 * 1024**2


def expired(*_):
    raise TimeoutError


def reap(process):
    os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
    signal.setitimer(signal.ITIMER_REAL, 0)
    _, status, usage = os.wait4(process.pid, 0)
    process.returncode = os.waitstatus_to_exitcode(status)
    return usage.ru_maxrss


def exchange(process, query, last):
    try:
        process.stdin.write(query.encode())
        if last:
            process.stdin.close()
        else:
            process.stdin.write(b'(echo "done")\n')
            process.stdin.flush()
    except BrokenPipeError:
        pass
    reply = b""
    while len(reply) < 4096:
        line = process.stdout.readline(4096)
        if not line:
            return reply, last, reap(process)
        if not last and line.strip() in (b'done', b'"done"'):
            with open(f"/proc/{process.pid}/status") as status:
                peak = next((int(s.split()[1]) for s in status if s.startswith("VmHWM:")), None)
            if peak is None:
                return reply, False, reap(process)
            return reply, True, peak
        reply += line
    os.kill(process.pid, signal.SIGKILL)
    return reply, False, reap(process)


def classify(reply, complete, code):
    text = reply.strip().decode(errors="replace")
    if any(s in text.lower() for s in ("memory", "bad_alloc", "cannot allocate")):
        return "resource_failure"
    if code and len(reply) < 4096:
        return "process_failure"
    if complete and text in ("sat", "unsat", "unknown"):
        return text
    return "malformed"


def session(command, queries):
    start = time.monotonic()
    results = []
    with subprocess.Popen(
        ["prlimit", f"--as={ADDRESS_BYTES}", *command],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    ) as process:
        previous = signal.signal(signal.SIGALRM, expired)
        try:
            for index, query in enumerate(queries):
                last = index == len(queries) - 1
                if index:
                    start = time.monotonic()
                try:
                    remaining = WALL_MS / 1000 - (time.monotonic() - start)
                    if remaining <= 0:
                        raise TimeoutError
                    signal.setitimer(signal.ITIMER_REAL, remaining)
                    reply, complete, peak = exchange(process, query, last)
                    outcome = classify(reply, complete, process.returncode)
                except TimeoutError:
                    os.kill(process.pid, signal.SIGKILL)
                    peak = reap(process)
                    outcome = "timeout"
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                result = dict(outcome=outcome, elapsed_ms=round((time.monotonic() - start) * 1000, 3),
                              peak_kib=peak)
                if outcome in ("malformed", "resource_failure", "process_failure"):
                    result.update(reply=reply[:512].decode(errors="replace"), exit=process.returncode)
                results.append(result)
                if not last and outcome not in ("sat", "unsat", "unknown"):
                    results.append(dict(outcome="session_lost", elapsed_ms=None, peak_kib=None))
                    break
        finally:
            signal.signal(signal.SIGALRM, previous)
            if process.returncode is None:
                process.kill()
    return results


def paired_queries(queries):
    contexts = []
    scopes = []
    for query in queries:
        context, claim, check = query.rstrip().rsplit("\n", 2)
        contexts.append(context)
        scopes.append(f"(push 1)\n{claim}\n{check}\n(pop 1)\n")
    if contexts[0] != contexts[1]:
        raise ValueError("admission and violation need the same context")
    return [contexts[0] + "\n" + scopes[0], scopes[1]]


def compare(rows, commands):
    cases = []
    first = {mode: {name: {} for name in commands} for mode in ("fresh", "paired")}
    for mode in first:
        for index, row in enumerate(rows):
            queries = [row[k + "_smt"] for k in KINDS]
            order = list(commands)
            if (index + (mode == "paired")) % 2:
                order.reverse()
            case = dict(goal=row["goal"], size=row["size"], case=row["case"], mode=mode,
                        order=order, disagreements=[])
            for name in order:
                if mode == "paired":
                    results = session(commands[name], paired_queries(queries))
                else:
                    results = [session(commands[name], [query])[0] for query in queries]
                case[name] = dict(zip(KINDS, results, strict=True))
                for kind, result in case[name].items():
                    if result["outcome"] != row["expected_" + kind]:
                        key = f"{row['goal']}/{row['case']}/{kind}"
                        first[mode][name].setdefault(key, row["size"])
            for kind in KINDS:
                if {case[name][kind]["outcome"] for name in order} == {"sat", "unsat"}:
                    case["disagreements"].append(kind)
            cases.append(case)
    return dict(first_failure=first, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--default-arrays", action="store_true")
    args = parser.parse_args()
    commands = {
        "z3": [os.getenv("GILT_Z3", "z3"), "-in", "-smt2"],
        "cvc5": [os.getenv("GILT_TEST_CVC5", "cvc5"), "--lang=smt2", "--incremental"],
    }
    if not args.default_arrays:
        commands["cvc5"].append("--arrays-exp")
    versions = {
        name: subprocess.check_output(
            ["prlimit", f"--as={ADDRESS_BYTES}", cmd[0], "--version"], text=True, timeout=3
        ).splitlines()[0]
        for name, cmd in commands.items()
    }
    rows = list(quantified.checked_cases())
    report = compare(rows, commands)
    report.update(version=1, versions=versions, flags={k: v[1:] for k, v in commands.items()},
                  wall_ms=WALL_MS, address_bytes=ADDRESS_BYTES,
                  quantified_v1_sha256=hashlib.sha256(quantified.FROZEN.read_bytes()).hexdigest())
    print(json.dumps(report, indent=2))
