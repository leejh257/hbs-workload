"""Mutation test of the SLH-DSA, PORS+FP, W+C/W+C_F+C and per-layer verifiers.

Each mutant changes one verifier (src/*.sol): "check" mutants remove or disable one check, "computation"
mutants change one computation (Merkle child order, an ADRS type, the SLH-DSA checksum shift). The matching
on-chain harness (tools/tamper_*_evm.cjs: every valid vector must verify, every tampered or rule-violating
vector of tools/tamper_*.py, tools/tamper_extra.py and tools/valid_dup.py must be rejected) is then run on the
mutant. The mutant is first compiled on its own; one that does not compile is reported as such, not as killed.
A mutant counts as killed only when the harness stops with one of its two assertions ("valid signature
rejected" or "tampered signature accepted"); any other failure is reported as an error. Checks of precompile
success are not mutated (the SHA-256 precompile fails only when out of gas). The source file is restored after
every mutant, and the harnesses do not write their result files while MUTANT is set.

Usage (from gasbench/): NODE_PATH=... python tools/mutate.py   -> results/mutation.csv
"""
import csv
import os
import subprocess

H = {"SlhDsaVerifierSha.sol": "tools/tamper_spx_evm.cjs",
     "PorsFpVerifierSha.sol": "tools/tamper_pfp_evm.cjs",
     "ForsCVerifierSha.sol": "tools/tamper_forsc_evm.cjs",
     "MixedVerifierSha.sol": "tools/tamper_mixed_evm.cjs",
     "PorsFpVerifierShaOpt.sol": "tools/tamper_pfp_evm.cjs"}     # the leaner verifier, with PFP_IMPL set
# (file, check, original text, replacement, occurrence)
MUT = []
for f in ("PorsFpVerifierSha.sol", "MixedVerifierSha.sol"):
    MUT += [(f, "signature length", "if (sig.length != SIGLEN) return false;", "", 0),
            (f, "index range (v < t)", "if lt(v, p_t) {", "if 1 {", 0),
            (f, "duplicate index skipped", "if eq(u, v) { dup := 1 break }", "if eq(u, v) { break }", 0),
            (f, "Octopus slots exhausted (sibling of a pair)", "if iszero(lt(aoff, aend)) { revert(0, 0) }", "", 0),
            (f, "Octopus slots exhausted (single node)", "if iszero(lt(aoff, aend)) { revert(0, 0) }", "", 1),
            (f, "unused Octopus slots zero", "if and(calldataload(aoff), TOP) { revert(0, 0) }", "", 0),
            (f, "root comparison", "ok := eq(node, root)", "ok := 1", 0)]
MUT += [("PorsFpVerifierSha.sol", "WOTS+C target sum", "if iszero(eq(x, p_swn)) { revert(0, 0) }", "", 0),
        ("MixedVerifierSha.sol", "WOTS+C target sum", "if iszero(eq(s, and(shr(16, lc), 0xffff))) { revert(0, 0) }", "", 0),
        ("ForsCVerifierSha.sol", "signature length", "if (sig.length != SIGLEN) return false;", "", 0),
        ("ForsCVerifierSha.sol", "FORS+C forced zero chunk", "if p_fc { if bits(add(64, mul(kk, p_a)), p_a) { revert(0, 0) } }", "", 0),
        ("ForsCVerifierSha.sol", "WOTS+C target sum", "if iszero(eq(x, p_swn)) { revert(0, 0) }", "", 0),
        ("ForsCVerifierSha.sol", "WOTS+C digit-sum mask step", "x := add(and(x, mk), and(shr(p_lgw, x), mk))", "x := add(x, and(shr(p_lgw, x), mk))", 0),
        ("ForsCVerifierSha.sol", "root comparison", "ok := eq(node, root)", "ok := 1", 0)]
MUT = [m + ("check",) for m in MUT]
# Removing the length check or the root comparison of the per-layer verifier leaves code that the via-IR
# compiler rejects (stack too deep); these weaker forms of the same mutation compile
MUT += [("MixedVerifierSha.sol", "signature length (only too short rejected)", "if (sig.length != SIGLEN) return false;",
         "if (sig.length < SIGLEN) return false;", 0, "check"),
        ("MixedVerifierSha.sol", "root comparison (last byte only)", "ok := eq(node, root)", "ok := eq(and(node, 0xff), and(root, 0xff))", 0, "check")]
MUT += [("SlhDsaVerifierSha.sol", "signature length", "if (sig.length != SIGLEN) return false;", "", 0, "check"),
        ("SlhDsaVerifierSha.sol", "root comparison", "ok := eq(node, root)", "ok := 1", 0, "check")]
SWAP = ("case 0 { mstore(0x456, node) mstore(0x466, calldataload(off)) }",
        "case 0 { mstore(0x456, calldataload(off)) mstore(0x466, node) }")
for f in ("SlhDsaVerifierSha.sol", "ForsCVerifierSha.sol", "PorsFpVerifierSha.sol", "MixedVerifierSha.sol"):
    MUT += [(f, "Merkle child order (left child always from signature)", SWAP[0], SWAP[1], 0, "computation"),
            (f, "hypertree node ADRS type 2 -> 0", "shl(168, layer), shl(104, tree)), shl(96, 2))",
             "shl(168, layer), shl(104, tree)), shl(96, 0))", 0, "computation")]
for f in ("ForsCVerifierSha.sol", "PorsFpVerifierSha.sol", "MixedVerifierSha.sol"):
    MUT += [(f, "WOTS+C digest ADRS type 7 -> 0", "or(hi, shl(96, 7))", "or(hi, shl(96, 0))", 0, "computation")]
MUT += [("SlhDsaVerifierSha.sol", "FORS roots ADRS type 4 -> 3", "shl(104, tree), shl(96, 4))", "shl(104, tree), shl(96, 3))", 0, "computation"),
        ("ForsCVerifierSha.sol", "FORS roots ADRS type 4 -> 3", "shl(104, tree), shl(96, 4))", "shl(104, tree), shl(96, 3))", 0, "computation"),
        ("SlhDsaVerifierSha.sol", "WOTS checksum alignment shift removed",
         "csum := shl(add(mod(sub(8, mod(l2b, 8)), 8), sub(256, shl(3, shr(3, add(l2b, 7))))), csum)",
         "csum := shl(sub(256, shl(3, shr(3, add(l2b, 7)))), csum)", 0, "computation")]


# the leaner PORS+FP verifier: every PORS+FP mutant whose text it contains
_opt = open("src/PorsFpVerifierShaOpt.sol").read()
MUT += [("PorsFpVerifierShaOpt.sol",) + m[1:] for m in list(MUT) if m[0] == "PorsFpVerifierSha.sol" and m[2] in _opt]


def replace_nth(s, old, new, n):
    i = -1
    for _ in range(n + 1):
        i = s.index(old, i + 1)
    return s[:i] + new + s[i + len(old):]


ONLY = os.environ.get("ONLY")            # optional "Verifier:check;..." subset, to rerun survivors
if ONLY:
    keep = {tuple(x.split(":", 1)) for x in ONLY.split(";")}
    MUT = [m for m in MUT if (m[0][:-4], m[1]) in keep]
COMPILE = """const fs=require("fs"),solc=require("solc");const f=process.argv[1];
const r=JSON.parse(solc.compile(JSON.stringify({language:"Solidity",sources:{"V.sol":{content:fs.readFileSync(f,"utf8")}},
settings:{viaIR:true,optimizer:{enabled:true,runs:200},evmVersion:"prague",outputSelection:{"*":{"*":["evm.bytecode.object"]}}}})));
const e=(r.errors||[]).filter(x=>x.severity==="error");if(e.length){console.error(e[0].message);process.exit(3);}"""
rows = []
for f, check, old, new, occ, kind in MUT:
    path = "src/" + f
    orig = open(path).read()
    try:
        open(path, "w").write(replace_nth(orig, old, new, occ))
        c = subprocess.run(["node", "-e", COMPILE, path], capture_output=True, text=True, timeout=1200)
        if c.returncode != 0:
            outcome, why = "does not compile", (c.stderr.strip().splitlines() or [""])[-1][:160]
        else:
            r = subprocess.run(["node", "--max-old-space-size=6000", H[f]], capture_output=True, text=True,
                               timeout=7200, env=dict(os.environ, MUTANT="1",
                                        **({"PFP_IMPL": f[:-4]} if f.startswith("PorsFpVerifierShaOpt") else {})))
            err = r.stderr
            if r.returncode == 0:
                outcome, why = "survived", ""
            elif "tampered signature accepted" in err or "valid signature rejected" in err:
                line = [x for x in err.splitlines() if "signature accepted" in x or "signature rejected" in x][0]
                outcome, why = "killed", line.split("Error: ")[-1][:160]
            else:
                outcome, why = "error", (err.strip().splitlines() or [""])[-1][:160]
    finally:
        open(path, "w").write(orig)
    rows.append({"verifier": f[:-4], "kind": kind, "mutation": check, "outcome": outcome, "by": why})
    print(f"{f[:-4]:20s} {kind:11s} {check:55s} {outcome} {why}", flush=True)
with open("results/mutation.csv" if not ONLY else "results/mutation_rerun.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(f"{sum(r['outcome'] == 'killed' for r in rows)} of {len(rows)} mutants killed; "
      f"{sum(r['outcome'] == 'survived' for r in rows)} survived; {sum(r['outcome'] not in ('killed', 'survived') for r in rows)} other")
