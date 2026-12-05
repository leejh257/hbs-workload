"""Send W+C_P+FP verification transactions to a local Prague chain (anvil) and record receipt gas.

Same method as tools/onchain.py: exec_gas = gasUsed - 21000 - 4 * calldata tokens (standard cost).
"""
import json, subprocess, os, sys, csv
RPC = "http://127.0.0.1:8545"
PK = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"


def sh(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout.strip()


def tokens(data):
    b = bytes.fromhex(data[2:])
    z = b.count(0)
    return z + 4 * (len(b) - z), len(b)


rows = []
art = json.load(open("out/PorsFpVerifierSha.sol/PorsFpVerifierSha.json"))
code = art["bytecode"]["object"]
for name in sys.argv[1:]:
    v = json.load(open(f"vectors/{name}.json"))
    args = (v["h"], v["d"], v["a"], v["k"], v["lgw"], v["mmax"], v["swn"])
    enc = sh("cast", "abi-encode", "constructor(uint256,uint256,uint256,uint256,uint256,uint256,uint256)", *map(str, args))
    addr = json.loads(sh("cast", "send", "--rpc-url", RPC, "--private-key", PK, "--json", "--create", code + enc[2:]))["contractAddress"]
    for i, (m, s) in enumerate(zip(v["msgs"], v["sigs"])):
        data = sh("cast", "calldata", "verify(bytes,bytes,bytes32,bytes32)", "0x" + m, "0x" + s,
                  "0x" + v["pk_seed"] + "00" * 16, "0x" + v["pk_root"] + "00" * 16)
        ok = sh("cast", "call", "--rpc-url", RPC, addr, data)
        rc = json.loads(sh("cast", "send", "--rpc-url", RPC, "--private-key", PK, "--json", "--gas-limit", "30000000", addr, data))
        gas = int(rc["gasUsed"], 16)
        tok, nbytes = tokens(data)
        floor = 21000 + 10 * tok
        rows.append(dict(set=name, impl="PorsFpVerifierSha", i=i, valid=int(ok[-1] == "1"), calldata_bytes=nbytes,
                         tokens=tok, gas_used=gas, floor=floor, floor_binds=int(gas == floor),
                         exec_gas=gas - 21000 - 4 * tok, sha_calls=v["verify_sha_calls"][i],
                         siglen=v["siglen"], model_sv=v["model_sv"]))
    print(name, "done", flush=True)
with open("results/onchain_pfp.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
