"""Source-level mutation testing of the RTL: how many deliberately broken designs do the tests
catch? (plan 18.2: "mutation kill rate").

Each mutant changes one operator or constant on one line of one RTL file, in a throwaway git
worktree (never in this tree). A mutant is
  - stillborn if Verilator lint rejects it (not counted),
  - killed if the test command fails,
  - survived if every test still passes (a test gap, or an equivalent mutant: inspect it).

    python -u test/mutation/mutate.py --n 40 --seed 1 --jobs 4 [--tests chip|lockstep|both]

Results go to test/mutation/results_<seed>.md. Run from the repo root after `. ./env.sh`.
Each mutant takes about 1-2 min (chip tests + lockstep regressions).
"""
import argparse
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILES = ["src/pex_engine.v", "src/pex_fifo.v", "src/pex_pins.v", "src/pex_clkdiv.v",
         "src/pex_host_spi.v", "src/pex_crc.v", "src/pex_imem.v", "src/tt_um_shadow30812_pex.v"]
# (pattern, replacement): each applied to one match on one line
OPS = [(r"==", "!="), (r"!=", "=="), (r"&&", "||"), (r"\|\|", "&&"),
       (r"(?<![<>=!])<(?![<=])", "<="), (r"<=(?=\s*[\w(])", "<"),
       (r"(?<![<>=!])>(?![>=])", ">="), (r">=", ">"),
       (r"\+ 1\b", "- 1"), (r"- 1\b", "+ 1"), (r"1'b0", "1'b1"), (r"1'b1", "1'b0"),
       (r"(?<![~&|^])~(?=[\w(])", ""), (r"(?<=[\s(])!(?=[\w(])", "")]


def candidates():
    out = []
    for f in FILES:
        with open(os.path.join(ROOT, f)) as fh:
            lines = fh.read().split("\n")
        formal = 0
        for i, line in enumerate(lines):
            code = line.split("//")[0]
            s = code.strip()
            if re.match(r"`ifdef\s+FORMAL", s):        # formal-only code is not the design
                formal = 1
            elif formal and s.startswith("`endif"):
                formal = 0
            if formal:
                continue
            if not s or s.startswith(("`", "module", "input", "output", "parameter",
                                      "localparam", "wire", "reg", "integer")):
                continue
            for pat, rep in OPS:
                if pat == r"<=(?=\s*[\w(])" and re.match(r"\s*\w[\w\[\]:.]*\s*<=", code):
                    continue                    # non-blocking assignment, not a compare
                for m in re.finditer(pat, code):
                    out.append((f, i, m.start(), m.end(), rep))
    return out


def run(cmd, cwd, timeout):
    """Run in its own process group so a timeout also kills the simulator under the shell."""
    p = subprocess.Popen(cmd, cwd=cwd, shell=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        raise
    return p.returncode, out


TESTS = {
    "chip": "cd test && make SIM_BUILD=sim_build/mut 2>&1 | grep -q ' FAIL=0 SKIP=0 '",
    "lockstep": "cd test/lockstep && python -m pytest -q -x -k 'regression or directed' >/dev/null",
}


def one(k, mut, tests, base, rev):
    f, i, a, b, rep = mut or (None,) * 5
    wt = tempfile.mkdtemp(prefix=f"mut{k}_", dir=base)
    try:
        subprocess.run(["git", "worktree", "add", "-q", "--detach", wt, rev], cwd=ROOT,
                       check=True)
        if mut is None:                              # control: no mutation
            desc = "control (unmutated)"
        else:
            path = os.path.join(wt, f)
            with open(path) as fh:
                lines = fh.read().split("\n")
            orig = lines[i]
            lines[i] = orig[:a] + rep + orig[b:]
            with open(path, "w") as fh:
                fh.write("\n".join(lines))
            desc = f"{f}:{i + 1}: `{orig.strip()}` -> `{lines[i].strip()}`"
        rc, _ = run("verilator --lint-only -Wno-fatal -Isrc src/*.v "
                    "--top-module tt_um_shadow30812_pex -Wno-lint -Wno-style "
                    "2>/dev/null", wt, 120)
        if rc:
            return k, "stillborn", desc, 0
        t0 = time.time()
        for name in tests:
            try:
                rc, _ = run(TESTS[name], wt, 600)   # control: ~90 s; a hang is a kill
            except subprocess.TimeoutExpired:
                rc = "timeout"
            if rc:
                return k, f"killed ({name})", desc, time.time() - t0
        return k, "survived", desc, time.time() - t0
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=ROOT)
        shutil.rmtree(wt, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tests", default="both")
    ap.add_argument("--dir", default=os.environ.get("TMPDIR", "/tmp"))
    ap.add_argument("--only", type=int, nargs="+", help="run only these sample indices "
                    "(to finish an interrupted run); prints, does not write results")
    ap.add_argument("--rev", help="commit to mutate (default HEAD; use the interrupted "
                    "run's commit)")
    args = ap.parse_args()
    tests = ["chip", "lockstep"] if args.tests == "both" else [args.tests]
    cands = candidates()
    rng = random.Random(args.seed)
    picks = rng.sample(cands, min(args.n, len(cands)))
    print(f"{len(cands)} candidate mutations, running {len(picks)} (seed {args.seed})")
    rev = subprocess.check_output(["git", "rev-parse", args.rev or "HEAD"], cwd=ROOT,
                                  text=True).strip()
    print(f"commit {rev[:7]} (pinned: later commits do not change this run)")
    ctl = one("control", None, tests, args.dir, rev)
    print(f"[control] {ctl[1]}  ({ctl[3]:.0f} s)", flush=True)
    if ctl[1] != "survived":
        sys.exit("the unmutated design fails the tests: fix the harness first")
    res = []
    with ThreadPoolExecutor(args.jobs) as ex:              # report each mutant as it finishes
        futs = [ex.submit(one, k, m, tests, args.dir, rev) for k, m in enumerate(picks)
                if args.only is None or k in args.only]
        for f in as_completed(futs):
            r = f.result()
            print(f"[{r[0]:3}] {r[1]:18} {r[2]}  ({r[3]:.0f} s)", flush=True)
            res.append(r)
    if args.only is not None:
        sys.exit(0)
    live = [r for r in res if r[1] != "stillborn"]
    killed = [r for r in live if r[1].startswith("killed")]
    rate = 100 * len(killed) / max(1, len(live))
    out = os.path.join(ROOT, "test", "mutation", f"results_{args.seed}.md")
    with open(out, "w") as fh:
        fh.write(f"# Mutation run, seed {args.seed}\n\n")
        fh.write(f"Commit {rev[:7]}, "
                 f"tests: {', '.join(tests)}. {len(cands)} candidate mutations, {len(picks)} sampled, "
                 f"{len(res) - len(live)} stillborn, {len(live)} live, **{len(killed)} killed "
                 f"({rate:.0f} %)**.\n\n| # | Result | Mutation |\n|---|---|---|\n")
        for r in sorted(res):
            fh.write(f"| {r[0]} | {r[1]} | {r[2].replace('|', chr(92) + '|')} |\n")
    print(f"killed {len(killed)}/{len(live)} live mutants ({rate:.0f} %); {out}")
    sys.exit(0)


if __name__ == "__main__":
    main()
