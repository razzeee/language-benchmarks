from hashlib import file_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from threading import Thread


CASES = {
    "numeric": ([], ""),
    "output": (["output"], "output.print(value);"),
    "wall": (["output", "clock"], "let t=clock.wall_ns(); assert(t>0); output.print(t);"),
    "monotonic": (["output", "clock"], "let a=clock.monotonic_ns(); let b=clock.monotonic_ns(); "
                  "assert(b>=a); output.print(a); output.print(b);"),
    "stdin": (["stream"], "let r=stream.read(data,0,1);"),
    "stdout": (["stream"], "data[0]=value; let r=stream.write(data,0,1);"),
    "stderr": (["stream"], "data[0]=value; let r=stream.write_error(data,0,1);"),
    "file_read": (["file"], "let r=file.read(2,data,1);"),
    "file_create": (["file"], "data[0]=value; let r=file.create(2,data,1);"),
    "file_replace": (["file"], "data[0]=value; let r=file.replace(2,data,1);"),
    "http": (["clock", "http"], "let end=clock.deadline_ns(3000000000); "
             "let r=http.get(2,data,1,512,1000,end); assert(r.status==200);"),
}


def source(name):
    modules, body = CASES[name]
    imports = "".join(f"import std.v1.{module}; " for module in modules)
    if modules and modules[-1] in ("stream", "file", "http"):
        body = "bytes data[1]; " + body + " assert(r.ok && r.count==1 && data[0]==42);"
    return "program { " + imports + "let value=arg(1)+2; assert(value==42); " + body + " }\n"


FIELDS = ("handles", "allocations", "pending_bytes", "transfers")
PEAK = {
    "file_read": (1, 0, 1, 1),
    "file_create": (2, 1, 1, 1),
    "file_replace": (2, 1, 1, 1),
    "http": (1, 1, 513, 1),
}
ZERO = (0, 0, 0, 0)


def validate(run, name, profile, interval=None):
    stdout = {"output": b"42\n", "stdout": b"*"}.get(name, b"")
    if name in ("wall", "monotonic"):
        count = 1 if name == "wall" else 2
        if interval is None or not re.fullmatch(rb"([0-9]{1,20}\n)" * count, run.stdout):
            raise ValueError(f"{name}: missing clock interval or invalid readings {run.stdout!r}")
        start, end = interval
        readings = list(map(int, run.stdout.splitlines()))
        if not start <= readings[0] <= readings[-1] <= end:
            raise ValueError(f"{name}: expected ordered readings in [{start}, {end}], got {readings}")
        stdout = run.stdout
    stderr = b"*" if name == "stderr" else b""
    if run.returncode or run.stdout != stdout or not run.stderr.startswith(stderr):
        raise ValueError(f"{name}: unexpected result {run}")
    if not profile:
        if run.stderr != stderr:
            raise ValueError(f"{name}: unexpected stderr {run.stderr!r}")
        return
    counts = run.stderr[len(stderr):]
    if not re.fullmatch(rb"profile( [0-9]+){8}\n", counts):
        raise ValueError(f"{name}: missing or malformed profile {counts!r}")
    values = tuple(map(int, counts.split()[1:]))
    if values != PEAK.get(name, ZERO) + ZERO:
        raise ValueError(f"{name}: unexpected I/O reservations {values}")
    return {"peak": dict(zip(FIELDS, values[:4])), "retained": dict(zip(FIELDS, values[4:]))}


def dependencies(program, name):
    elf = subprocess.check_output(
        ["readelf", "-W", "-d", "--dyn-syms", program],
        text=True, env=dict(os.environ, LC_ALL="C"), timeout=5,
    )
    needed = sorted(re.findall(r"\(NEEDED\).*?\[(.*?)\]", elf))
    imports = sorted(re.findall(r"\bUND +([^@\s]+)", elf))
    network = {"socket", "connect", "getaddrinfo", "send", "recv", "sendto", "recvfrom"}
    if name == "http":
        if "curl_easy_perform" not in imports or not any(lib.startswith("libcurl.so.") for lib in needed):
            raise ValueError(f"{name}: missing libcurl")
    elif (needed != ["libc.so.6"] or not imports or network.intersection(imports)
          or any(symbol.startswith("curl_") for symbol in imports)):
        raise ValueError(f"{name}: unexpected dependencies {needed}, {imports}")
    if name in ("wall", "monotonic") and "clock_gettime" not in imports:
        raise ValueError(f"{name}: missing clock_gettime")
    if name == "numeric":
        allowed = set("""
            __libc_start_main __errno_location __isoc23_strtoull strtoull
            __gmon_start__ __cxa_finalize __stack_chk_fail _ITM_registerTMCloneTable
            _ITM_deregisterTMCloneTable fputs fputc fprintf fflush exit fwrite stdout stderr
        """.split())
        if extra := set(imports) - allowed:
            raise ValueError(f"{name}: unreviewed imports {extra}")
    return {"needed": needed, "imports": imports}


def instrument(directory, name):
    text = (directory / "program.c").read_text()
    for marker, replacement in [
        ("static int reserve_io(", "static void observe(U current[4]);\nstatic int reserve_io("),
        ("io_available.bytes-=cost.bytes;", "io_available.bytes-=cost.bytes; observe((U[4]){0});"),
        ("int main(", "static int run_program("),
    ]:
        if text.count(marker) != 1:
            raise ValueError(f"{name}: ambiguous or missing instrumentation point: {marker}")
        text = text.replace(marker, replacement)
    path = directory / "profile.c"
    path.write_text(text + "\n" + Path(__file__).with_suffix(".c").read_text())
    flags = ["-pthread", "-lcurl"] if name == "http" else []
    subprocess.run(["gcc", "-std=c11", "-O2", "-pipe", "-s", path, "-o", directory / "profile",
                    *flags], check=True, timeout=20)


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append(self.path)
        self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\n\r\n*")


def replay(program, name, profile):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "data"
        args = [program, "40"]
        if name in ("wall", "monotonic"):
            clock = time.CLOCK_REALTIME if name == "wall" else time.CLOCK_MONOTONIC
            previous = None
            for _ in range(2):
                start = time.clock_gettime_ns(clock)
                if previous is not None and start <= previous:
                    raise ValueError(f"{name}: host clock did not advance between runs")
                run = subprocess.run(args, cwd=work, capture_output=True, timeout=5)
                end = time.clock_gettime_ns(clock)
                result = validate(run, name, profile, (start, end))
                previous = end
            return result
        if name.startswith("file_"):
            args.append(path)
            if name != "file_create":
                path.write_bytes(b"*" if name == "file_read" else b"old")
        if name == "http":
            with HTTPServer(("127.0.0.1", 0), Fixture) as server:
                server.requests = []
                server.timeout = 5
                thread = Thread(target=server.handle_request, daemon=True)
                thread.start()
                args.append(f"http://127.0.0.1:{server.server_port}/sample")
                run = subprocess.run(args, cwd=work, capture_output=True, timeout=6)
                thread.join(6)
                if server.requests != ["/sample"]:
                    raise ValueError(f"http: unexpected requests {server.requests}")
        else:
            run = subprocess.run(args, cwd=work, input=b"*", capture_output=True, timeout=5)
        result = validate(run, name, profile)
        if name.startswith("file_") and (list(Path(work).iterdir()) != [path] or path.read_bytes() != b"*"):
            raise ValueError(f"{name}: unexpected file contents or staging residue")
        if name in ("numeric", "stdin", "file_read"):
            if name == "numeric":
                args[1] = "39"
            if name == "file_read":
                path.write_bytes(b"!")
            bad = subprocess.run(args, cwd=work, input=b"!", capture_output=True, timeout=5)
            if (bad.returncode, bad.stdout, bad.stderr) != (2, b"", b"gilt: assertion failed\n"):
                raise ValueError(f"{name}: negative case failed {bad}")
        return result


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def rejection(command, out, route, module):
    probe = subprocess.run([*command, "--emit", route, "--out", out],
                           capture_output=True, text=True, timeout=10)
    diagnostic = (probe.stdout + probe.stderr).splitlines()
    if (probe.returncode != 1 or out.exists() or not diagnostic
            or f"error[runtime-target]: `{route}`" not in diagnostic[0]
            or f"std.v1.{module}" not in diagnostic[0]):
        raise ValueError(f"unexpected {route} result {probe}")
    return diagnostic[0]


def compare(compiler):
    compiler_hash = digest(compiler)
    rows = {}
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for name in CASES:
            directory = root / name
            src = root / f"{name}.gilt"
            src.write_text(source(name))
            command = [compiler, "runtime", src]
            build = subprocess.run([*command, "--backend", "c", "--out", directory],
                                   capture_output=True, timeout=30)
            if build.returncode:
                raise ValueError(f"{name}: {build.stdout!r} {build.stderr!r}")
            manifest = json.loads(build.stdout)
            program = directory / "program"
            artifact, = manifest["artifacts"]
            if (manifest["compiler_sha256"] != compiler_hash or manifest["source_sha256"] != digest(src)
                    or artifact["sha256"] != digest(program)):
                raise ValueError(f"{name}: compiler, source or artifact digest mismatch")
            instrument(directory, name)
            replay(program, name, False)
            rows[name] = replay(directory / "profile", name, True)
            rows[name]["sha256"] = artifact["sha256"]
            rows[name]["source_sha256"] = manifest["source_sha256"]
            if name != "numeric":
                for route in ("module", "sharedlib"):
                    rows[name][route] = rejection(command, root / route, route, CASES[name][0][-1])
        for name, row in rows.items():
            program = root / name / "program"
            row.update(dependencies(program, name))
            row["bytes"] = program.stat().st_size
            row["delta_bytes"] = row["bytes"] - rows["numeric"]["bytes"]
        return {
            "protocol": "runtime-services-v2",
            "compiler_sha256": compiler_hash,
            "abi": artifact["abi"],
            "gcc": subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
            "cases": rows,
        }


if __name__ == "__main__":
    print(json.dumps(compare(Path(os.environ["GILT_BIN"])), indent=2))
