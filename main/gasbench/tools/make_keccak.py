"""Write KECCAK256 variants of the FORS+C and PORS+FP verifiers (src/*Keccak.sol): every SHA-256 precompile call
`if iszero(staticcall(gas(), 0x02, in, len, out, 0x20)) { revert(0, 0) }` becomes `mstore(out, keccak256(in, len))`,
with every input layout unchanged (including the 48 zero bytes that pad PK.seed for SHA-2). Signers and the second
verifier switch with HBS_HASH=keccak (tools/porsfp_ref.py)."""
import re, sys, pathlib
SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
PAT = "if iszero(staticcall(gas(), 0x02, "


def split_args(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "," and depth == 0:
            out.append(cur.strip()); cur = ""; continue
        depth += ch == "("; depth -= ch == ")"
        cur += ch
    out.append(cur.strip())
    return out


for name in ("ForsCVerifierSha", "PorsFpVerifierSha", "PorsFpVerifierShaOpt"):
    t = (SRC / f"{name}.sol").read_text()
    n = 0
    while PAT in t:
        i = t.index(PAT); j = i + len(PAT); depth = 1; k = j
        while depth:                      # find the closing parenthesis of staticcall(
            depth += t[k] == "("; depth -= t[k] == ")"; k += 1
        args = split_args(t[j:k - 1])     # in, len, out, 0x20
        assert len(args) == 4 and args[3] == "0x20", args
        end = t.index("{ revert(0, 0) }", k) + len("{ revert(0, 0) }")
        assert t[k:end].strip().startswith(") {"), t[k:end]
        t = t[:i] + f"mstore({args[2]}, keccak256({args[0]}, {args[1]}))" + t[end:]
        n += 1
    new = name.replace("Sha", "Keccak")
    t = t.replace(f"contract {name}", f"contract {new}")
    (SRC / f"{new}.sol").write_text(t)
    print(new, n, "calls")
