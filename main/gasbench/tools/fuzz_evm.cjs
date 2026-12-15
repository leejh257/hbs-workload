// Differential fuzzing, step 2: runs every case of vectors/fuzz_cases.jsonl (tools/fuzz_gen.py) on the compiled
// verifier in the EthereumJS EVM (Prague; solc 0.8.28, via-IR, optimizer 200 runs) and compares its verdict
// (true; false or revert = reject) with the expected verdict. Also records the execution gas of every call, so that
// rejected inputs can be checked not to cost more than valid ones.
// Usage (from gasbench/): node tools/fuzz_evm.cjs  -> results/fuzz_evm.csv (one row per case), summary on stdout
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder } = require("ethers");
const { Interface } = require("ethers");

const coder = AbiCoder.defaultAbiCoder();
const b32 = (h) => "0x" + h.padEnd(64, "0");
const caller = createAddressFromString("0x" + "11".repeat(20));
const arts = {};
function compile(impl) {
  if (arts[impl]) return arts[impl];
  const src = fs.readFileSync(`src/${impl}.sol`, "utf8");
  const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity", sources: { "V.sol": { content: src } },
    settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
                outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
  const errs = (res.errors || []).filter((e) => e.severity === "error");
  if (errs.length) throw new Error(JSON.stringify(errs));
  const name = Object.keys(res.contracts["V.sol"]).find((n) => n === impl) || Object.keys(res.contracts["V.sol"])[0];
  const art = res.contracts["V.sol"][name];
  return (arts[impl] = { art, iface: new Interface(art.abi) });
}
function ctorArgs(impl, j) {
  if (impl === "ForsCVerifierSha") return coder.encode(Array(7).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw, j.swn, j.forsc]);
  if (impl.startsWith("PorsFpVerifierSha")) return coder.encode(Array(7).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw, j.mmax, j.swn]);
  if (impl === "MixedVerifierSha") return coder.encode(["uint256","uint256","uint256","uint256","uint256[]","uint256","uint256[]","uint256"],
    [j.h, j.d, j.a, j.k, j.lgws, j.kinds, j.swns, j.mmax]);
  if (impl === "SlhDsaVerifierSha") return coder.encode(Array(5).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw]);
  throw new Error(impl);
}
(async () => {
  // FUZZ_KEY=base/impl runs one configuration and appends to results/fuzz_evm.csv (the EVM's state grows with every
  // call, so the EVM is recreated every 300 calls and each configuration runs in its own process)
  const only = process.env.FUZZ_KEY;
  let evm, deployed, calls = 0;
  const fresh = async () => { evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) }); deployed = {}; };
  await fresh();
  const lines = fs.readFileSync("vectors/fuzz_cases.jsonl", "utf8").trim().split("\n");
  const out = only ? [] : ["base,impl,i,kind,changed,expected,evm,reverted,exec_gas"];
  const sum = {};
  for (const line of lines) {
    const c = JSON.parse(line);
    const key = c.base + "/" + c.impl;
    if (only && key !== only) continue;
    if (++calls % 300 === 0) await fresh();
    if (!deployed[key]) {
      const j = JSON.parse(fs.readFileSync(`vectors/${c.base}.json`));
      const { art, iface } = compile(c.impl);
      const dep = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + ctorArgs(c.impl, j).slice(2)), gasLimit: 30_000_000n });
      if (dep.execResult.exceptionError) throw new Error("deploy failed " + key);
      deployed[key] = { addr: dep.createdAddress, iface };
    }
    const d = deployed[key];
    const data = d.iface.encodeFunctionData("verify", ["0x" + c.msg, "0x" + c.sig, b32(c.pk_seed), b32(c.pk_root)]);
    const r = await evm.runCall({ caller, to: d.addr, data: hexToBytes(data), gasLimit: 30_000_000n });
    const reverted = !!r.execResult.exceptionError;
    const ok = !reverted && d.iface.decodeFunctionResult("verify", bytesToHex(r.execResult.returnValue))[0];
    out.push([c.base, c.impl, c.i, c.kind, c.changed ? 1 : 0, c.expected ? 1 : 0, ok ? 1 : 0, reverted ? 1 : 0,
              r.execResult.executionGasUsed.toString()].join(","));
    const s = (sum[key] = sum[key] || { n: 0, agree: 0, acceptedChanged: 0, reverted: 0 });
    s.n++; s.agree += (ok === c.expected) ? 1 : 0; s.acceptedChanged += (ok && c.changed) ? 1 : 0; s.reverted += reverted ? 1 : 0;
  }
  if (only) fs.appendFileSync("results/fuzz_evm.csv", out.join("\n") + "\n");
  else fs.writeFileSync("results/fuzz_evm.csv", out.join("\n") + "\n");
  for (const [k, s] of Object.entries(sum)) console.log(k, JSON.stringify(s));
  const tot = Object.values(sum).reduce((a, s) => ({ n: a.n + s.n, agree: a.agree + s.agree, acc: a.acc + s.acceptedChanged }), { n: 0, agree: 0, acc: 0 });
  console.log(`${tot.n} cases, ${tot.agree} agree with the expected verdict, ${tot.acc} changed inputs accepted`);
})().catch((e) => { console.error(e); process.exit(1); });
