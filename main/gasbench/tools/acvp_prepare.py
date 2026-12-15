"""Prepare NIST ACVP SLH-DSA sigVer cases for tools/acvp_spx_evm.cjs.

Input : internalProjection.json of SLH-DSA-sigVer-FIPS205 from github.com/usnistgov/ACVP-Server (gen-val/json-files).
Keeps SLH-DSA-SHA2-128s and -128f, the internal interface and the external pure interface (for which the message
is M' = 0x00 || len(ctx) || ctx || M, FIPS 205 Algorithm 22). Output: vectors/acvp/slhdsa_sigver.json.
Usage (from gasbench/): python tools/acvp_prepare.py path/to/internalProjection.json
"""
import json, os, sys

P = {"SLH-DSA-SHA2-128s": (63, 7, 12, 14, 4), "SLH-DSA-SHA2-128f": (66, 22, 6, 33, 4)}
d = json.load(open(sys.argv[1]))
out = []
for g in d["testGroups"]:
    if g["parameterSet"] not in P or g.get("preHash") == "preHash":
        continue
    h, dd, a, k, lgw = P[g["parameterSet"]]
    for t in g["tests"]:
        m = t["message"]
        if g["signatureInterface"] == "external":
            ctx = t.get("context", "")
            m = "00" + format(len(ctx) // 2, "02x") + ctx + m
        pk = t["pk"]
        out.append(dict(tgId=g["tgId"], tcId=t["tcId"], set=g["parameterSet"], iface=g["signatureInterface"],
                        h=h, d=dd, a=a, k=k, lgw=lgw, msg=m.lower(), sig=t["signature"].lower(),
                        pk_seed=pk[:32].lower(), pk_root=pk[32:].lower(), expected=int(t["testPassed"]),
                        reason=t.get("reason", "")))
os.makedirs("vectors/acvp", exist_ok=True)
json.dump(out, open("vectors/acvp/slhdsa_sigver.json", "w"))
print(len(out), "cases,", sum(o["expected"] for o in out), "valid")
