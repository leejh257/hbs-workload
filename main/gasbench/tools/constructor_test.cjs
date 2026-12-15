// Constructor checks: every verifier must refuse parameters that void its security or overflow an address field
// (no signed few-time tree, a = 0, a shift that wraps t, layer height above 32, unreachable or oversized target
// sums, non-FIPS digit widths for the SLH-DSA verifier), and must accept the parameters of every measured set.
// Usage (from gasbench/): node tools/constructor_test.cjs  -> results/constructor_test.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes } = require("@ethereumjs/util");
const { AbiCoder } = require("ethers");
const coder = AbiCoder.defaultAbiCoder();
const caller = createAddressFromString("0x" + "11".repeat(20));
const bin = {};
const compile = (impl) => bin[impl] || (bin[impl] = (() => {
  const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity", sources: { "V.sol": { content: fs.readFileSync(`src/${impl}.sol`, "utf8") } },
    settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague", outputSelection: { "*": { "*": ["evm.bytecode.object"] } } } })));
  return res.contracts["V.sol"][impl].evm.bytecode.object;
})());
const U7 = Array(7).fill("uint256"), U5 = Array(5).fill("uint256");
const MX = ["uint256", "uint256", "uint256", "uint256", "uint256[]", "uint256", "uint256[]", "uint256"];
// [verifier, types, args, should deploy, description]
const cases = [
  ["SlhDsaVerifierSha", U5, [2, 1, 4, 0, 4], false, "k = 0 (no FORS tree; forgeable)"],
  ["SlhDsaVerifierSha", U5, [20, 2, 0, 14, 4], false, "a = 0"],
  ["SlhDsaVerifierSha", U5, [20, 2, 12, 14, 3], false, "w = 8 (not a FIPS 205 digit width)"],
  ["SlhDsaVerifierSha", U5, [80, 2, 12, 14, 4], false, "layer height 40"],
  ["SlhDsaVerifierSha", U5, [0, 5, 12, 14, 4], false, "h = 0 (one WOTS key on every layer)"],
  ["SlhDsaVerifierSha", U5, [20, 2, 12, 14, 4], true, "measured set (20,2,12,14,4)"],
  ["SlhDsaVerifierSha", U5, [63, 7, 12, 14, 4], true, "SLH-DSA-SHA2-128s"],
  ["ForsCVerifierSha", U7, [20, 2, 12, 1, 2, 60, 1], false, "k = 1 with one forced tree (no signed tree)"],
  ["ForsCVerifierSha", U7, [20, 2, 12, 0, 2, 60, 0], false, "k = 0"],
  ["ForsCVerifierSha", U7, [20, 2, 0, 14, 2, 60, 1], false, "a = 0"],
  ["ForsCVerifierSha", U7, [20, 2, 12, 14, 2, 200, 1], false, "target sum above l(w-1)"],
  ["ForsCVerifierSha", U7, [64, 1, 12, 14, 2, 96, 1], false, "layer height 64"],
  ["ForsCVerifierSha", U7, [0, 1, 12, 14, 2, 96, 1], false, "h = 0 (one WOTS+C key on every layer)"],
  ["ForsCVerifierSha", U7, [0, 300, 12, 14, 2, 96, 1], false, "d = 300 (layer field wraps)"],
  ["ForsCVerifierSha", U7, [20, 2, 12, 14, 2, 132, 1], true, "Ethereum high-volume set"],
  ["PorsFpVerifierSha", U7, [20, 4, 9, 0, 4, 112, 294], false, "k = 0"],
  ["PorsFpVerifierSha", U7, [20, 4, 256, 16, 4, 112, 294], false, "a = 256 (t wraps to 0)"],
  ["PorsFpVerifierSha", U7, [20, 4, 0, 16, 4, 112, 294], false, "a = 0"],
  ["PorsFpVerifierSha", U7, [20, 4, 9, 16, 4, 112, 500], false, "target sum above l(w-1)"],
  ["PorsFpVerifierSha", U7, [0, 1, 9, 16, 4, 112, 294], false, "h = 0"],
  ["PorsFpVerifierSha", U7, [20, 4, 9, 16, 4, 112, 294], true, "OP median ordinary set"],
  ["PorsFpVerifierShaOpt", U7, [20, 4, 9, 0, 4, 112, 294], false, "k = 0"],
  ["PorsFpVerifierShaOpt", U7, [20, 4, 256, 16, 4, 112, 294], false, "a = 256"],
  ["PorsFpVerifierShaOpt", U7, [20, 4, 9, 16, 4, 112, 294], true, "OP median ordinary set"],
  ["MixedVerifierSha", MX, [20, 4, 9, 0, [4, 4, 4, 4], 15, [294, 294, 294, 294], 112], false, "k = 0"],
  ["MixedVerifierSha", MX, [20, 4, 9, 16, [4, 4, 4, 4], 15, [70000, 294, 294, 294], 112], false, "target sum >= 2^16"],
  ["MixedVerifierSha", MX, [20, 4, 9, 16, [4, 4, 4, 4], 14, [294, 294, 294, 294], 112], false, "nonzero target sum for a WOTS+ layer"],
  ["MixedVerifierSha", MX, [20, 4, 9, 16, [4, 4, 4, 4], 15, [294, 294, 294, 294], 112], true, "uniform WOTS+C configuration"],
];
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  const out = ["verifier,description,expected_deploy,deployed,pass"];
  let fail = 0;
  for (const [impl, types, args, expect, desc] of cases) {
    const r = await evm.runCall({ caller, data: hexToBytes("0x" + compile(impl) + coder.encode(types, args).slice(2)), gasLimit: 30_000_000n });
    const deployed = !r.execResult.exceptionError;
    const pass = deployed === expect;
    if (!pass) fail++;
    out.push([impl, `"${desc}"`, expect ? 1 : 0, deployed ? 1 : 0, pass ? 1 : 0].join(","));
  }
  // every measured vector must still deploy
  let vec = 0;
  for (const f of fs.readdirSync("vectors").filter((f) => f.endsWith(".json") && !f.startsWith("tamper") && !f.startsWith("fuzz"))) {
    const j = JSON.parse(fs.readFileSync("vectors/" + f));
    let impl, types, args;
    if (j.family === "W+C_P+FP mixed") { impl = "MixedVerifierSha"; types = MX; args = [j.h, j.d, j.a, j.k, j.lgws, j.kinds, j.swns, j.mmax]; }
    else if (j.family === "W+C_P+FP") { impl = "PorsFpVerifierSha"; types = U7; args = [j.h, j.d, j.a, j.k, j.lgw, j.mmax, j.swn]; }
    else if (j.family === "W+C" || j.family === "W+C_F+C" || j.forsc !== undefined) { impl = "ForsCVerifierSha"; types = U7; args = [j.h, j.d, j.a, j.k, j.lgw, j.swn, j.forsc]; }
    else if (j.lgw !== undefined && j.h !== undefined) { impl = "SlhDsaVerifierSha"; types = U5; args = [j.h, j.d, j.a, j.k, j.lgw]; }
    else continue;
    const r = await evm.runCall({ caller, data: hexToBytes("0x" + compile(impl) + coder.encode(types, args).slice(2)), gasLimit: 30_000_000n });
    const ok = !r.execResult.exceptionError;
    if (!ok) { fail++; out.push([impl, `"measured vector ${f}"`, 1, 0, 0].join(",")); }
    vec++;
  }
  out.push(`all,"${vec} measured vector files",1,1,${fail ? 0 : 1}`);
  fs.writeFileSync("results/constructor_test.csv", out.join("\n") + "\n");
  console.log(`${cases.length} constructor cases and ${vec} measured vector files; failures: ${fail}`);
  process.exit(fail ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
