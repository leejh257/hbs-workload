// On-chain check of the mixed-hypertree PORS+FP verifier without Foundry: compiles src/MixedVerifierSha.sol with
// solc-js (0.8.28, via-IR, optimizer 200 runs, EVM version prague, as in foundry.toml), deploys it in
// the EthereumJS EVM, and checks that every valid signature of vectors/fc_*.json and vectors/wc_*.json
// verifies and that every tampered signature of vectors/tamper_mixed.json (tools/tamper_forsc.py),
// including the unground FORS+C signatures of vectors/fcng_*.json, is rejected or reverts.
//
// Setup: npm i solc@0.8.28 @ethereumjs/evm @ethereumjs/common @ethereumjs/util ethers@6
// Usage (from gasbench/): node tools/tamper_mixed_evm.cjs
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");

const src = fs.readFileSync("src/MixedVerifierSha.sol", "utf8");
const input = {
  language: "Solidity",
  sources: { "MixedVerifierSha.sol": { content: src } },
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } },
};
const res = JSON.parse(solc.compile(JSON.stringify(input)));
const errs = (res.errors || []).filter((e) => e.severity === "error");
if (errs.length) { console.error(errs); process.exit(1); }
const art = res.contracts["MixedVerifierSha.sol"]["MixedVerifierSha"];
const iface = new Interface(art.abi);
const coder = AbiCoder.defaultAbiCoder();
const b32 = (h) => "0x" + h.padEnd(64, "0");   // bytes32(bytes16) is left-aligned, as in the Foundry test
const caller = createAddressFromString("0x" + "11".repeat(20));

(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  const vecs = {};
  for (const f of fs.readdirSync("vectors").filter((f) => /^mx_.*\.json$/.test(f))) {
    const j = JSON.parse(fs.readFileSync("vectors/" + f));
    const args = coder.encode(["uint256","uint256","uint256","uint256","uint256[]","uint256","uint256[]","uint256"],
      [j.h, j.d, j.a, j.k, j.lgws, j.kinds, j.swns, j.mmax]).slice(2);
    const dep = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + args), gasLimit: 30_000_000n });
    if (dep.execResult.exceptionError) throw new Error("deploy failed " + f);
    vecs[j.name] = { j, addr: dep.createdAddress };
  }
  const call = async (v, msg, sig) => {
    const data = iface.encodeFunctionData("verify", ["0x" + msg, "0x" + sig, b32(v.j.pk_seed), b32(v.j.pk_root)]);
    const r = await evm.runCall({ caller, to: v.addr, data: hexToBytes(data), gasLimit: 30_000_000n });
    if (r.execResult.exceptionError) return false;                       // revert counts as rejection
    return iface.decodeFunctionResult("verify", bytesToHex(r.execResult.returnValue))[0];
  };
  let valid = 0;
  for (const v of Object.values(vecs).filter((v) => !v.j.name.startsWith("fcng_")))
    for (let i = 0; i < v.j.sigs.length; i++) {
      if (!(await call(v, v.j.msgs[i], v.j.sigs[i]))) throw new Error(`valid signature rejected: ${v.j.name} ${i}`);
      valid++;
    }
  const cases = JSON.parse(fs.readFileSync("vectors/tamper_mixed.json"));
  if (fs.existsSync("vectors/tamper_extra_mixed.json"))   // tools/tamper_extra.py
    cases.push(...JSON.parse(fs.readFileSync("vectors/tamper_extra_mixed.json")));
  const byField = {};
  for (const c of cases) {
    if (await call(vecs[c.set], c.msg, c.sig)) throw new Error(`tampered signature accepted: ${c.set} ${c.i} ${c.field}`);
    byField[c.field] = (byField[c.field] || 0) + 1;
  }
  const lines = ["field,rejected"].concat(Object.entries(byField).map(([f, n]) => `"${f}",${n}`));
  if (!process.env.MUTANT) fs.writeFileSync("results/tamper_mixed_evm.csv", lines.join("\n") + "\n");
  console.log(`${valid} valid signatures verified; ${cases.length} tampered signatures rejected on chain`);
})().catch((e) => { console.error(e); process.exit(1); });
