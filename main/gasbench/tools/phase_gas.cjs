// Attribute the execution gas of each verification to phases, from the EVM step trace (no regression).
// Usage (from gasbench/): NODE_PATH=... node tools/phase_gas.cjs VECTOR [VECTOR ...] > results/phase_gas.csv
// Works for WOTS+C/FORS(+C) (ForsCVerifierSha) and WOTS+C/PORS+FP (PorsFpVerifierSha; IMPL=PorsFpVerifierShaOpt for
// the leaner verifier). Phases, in execution order:
//   setup     : dispatcher, ABI decoding and everything before the first SHA-256 call
//   hmsg      : the H_msg stream (calls reading 0xe00) and the work between them: randomizer, index extraction,
//               for PORS+FP the rejection sampling and the sorted insertion of the k indices
//   ft        : the few-time layer, from its first leaf hash to its last hash (leaves, FORS trees or the Octopus pass,
//               root compression)
//   ft_tail   : from the last few-time hash to the first WOTS+C digest (PORS+FP: the zero check of unused slots)
//   ht        : the WOTS+C hypertree and the final comparison
// For each phase: the gas of its SHA-256 calls (STATICCALL including the precompile), the number of calls, and the
// gas of all other instructions. The precompile itself is warm (a warm-up call precedes the measured one).
const fs = require("fs"); const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");
const coder = AbiCoder.defaultAbiCoder();
const caller = createAddressFromString("0x" + "11".repeat(20));
const b32 = (h) => "0x" + h.padEnd(64, "0");
const cache = {};
function compile(impl) {
  if (cache[impl]) return cache[impl];
  const out = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity", sources: { "V.sol": { content: fs.readFileSync(`src/${impl}.sol`, "utf8") } },
    settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague", outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
  return (cache[impl] = out.contracts["V.sol"][impl]);
}
(async () => {
  console.log("name,family,impl,sig,k,a,mmax,lgw,total,phase,calls,call_gas,other_gas");
  for (const name of process.argv.slice(2)) {
    const j = JSON.parse(fs.readFileSync(`vectors/${name}.json`));
    const pfp = j.family === "W+C_P+FP";
    const impl = pfp ? (process.env.IMPL || "PorsFpVerifierSha") : "ForsCVerifierSha";
    const art = compile(impl); const iface = new Interface(art.abi);
    const args = pfp ? [j.h, j.d, j.a, j.k, j.lgw, j.mmax, j.swn] : [j.h, j.d, j.a, j.k, j.lgw, j.swn, j.forsc ? 1 : 0];
    const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
    const dep = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + coder.encode(Array(7).fill("uint256"), args).slice(2)), gasLimit: 30_000_000n });
    const to = dep.createdAddress;
    const call = (i) => iface.encodeFunctionData("verify", ["0x" + j.msgs[i], "0x" + j.sigs[i], b32(j.pk_seed), b32(j.pk_root)]);
    await evm.runCall({ caller, to, data: hexToBytes(call(0)), gasLimit: 30_000_000n });   // warm-up (warms 0x02)
    for (let i = 0; i < j.sigs.length; i++) {
      const steps = [];
      const hook = (ev) => { if (ev.depth === 0) steps.push([ev.opcode.name, ev.gasLeft, ev.stack.length >= 4 ? [ev.stack[ev.stack.length - 3], ev.stack[ev.stack.length - 4]] : null]); };
      evm.events.on("step", hook);
      const r = await evm.runCall({ caller, to, data: hexToBytes(call(i)), gasLimit: 30_000_000n });
      evm.events.off("step", hook);
      const ok = BigInt(Array.from(r.execResult.returnValue).slice(-1)[0] || 0);
      if (r.execResult.exceptionError || ok !== 1n) throw new Error(`${name} sig ${i} invalid`);
      // locate phase boundaries: first and last few-time hash, first WOTS+C digest (106-byte input)
      const calls = [];
      steps.forEach((s, t) => { if (s[0] === "STATICCALL") calls.push([t, s[2][0], s[2][1]]); });
      const firstFt = calls.find((c) => c[1] === 0x400n && c[0] > 0 && calls.some((d) => d[1] === 0xe00n && d[0] < c[0]));
      const firstHt = calls.find((c) => c[2] === 106n);
      const ftCalls = calls.filter((c) => c[0] >= firstFt[0] && c[0] < firstHt[0]);
      const lastFt = ftCalls[ftCalls.length - 1];
      const firstCall = calls[0];
      const phaseOf = (t) => t < firstCall[0] ? "setup" : t < firstFt[0] ? "hmsg" : t <= lastFt[0] ? "ft" : t < firstHt[0] ? "ft_tail" : "ht";
      const acc = {};
      for (const p of ["setup", "hmsg", "ft", "ft_tail", "ht"]) acc[p] = [0, 0n, 0n];
      for (let t = 0; t + 1 < steps.length; t++) {
        const cost = steps[t][1] - steps[t + 1][1];
        const a = acc[phaseOf(t)];
        if (steps[t][0] === "STATICCALL") { a[0]++; a[1] += cost; } else a[2] += cost;
      }
      const total = r.execResult.executionGasUsed;
      for (const p of ["setup", "hmsg", "ft", "ft_tail", "ht"])
        console.log([name, j.family, impl, i, j.k, j.a, j.mmax || 0, j.lgw, total, p, acc[p][0], acc[p][1], acc[p][2]].join(","));
    }
  }
})();
