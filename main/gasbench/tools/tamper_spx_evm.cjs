// Valid and tampered signatures against the SLH-DSA-construction verifier (src/SlhDsaVerifierSha.sol), in the
// EthereumJS EVM (Prague). Every valid vector must verify; for the first two signatures of each set, one byte is
// flipped in each signature field (randomizer, FORS leaf secret, FORS authentication node, WOTS chain value,
// hypertree authentication node; first and last of each where the field repeats), the signature is shortened
// and lengthened by 16 bytes, and the message, PK.seed and PK.root are changed: all must be rejected.
// Usage (from gasbench/): node tools/tamper_spx_evm.cjs   -> results/tamper_spx_evm.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");
const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity",
  sources: { "V.sol": { content: fs.readFileSync("src/SlhDsaVerifierSha.sol", "utf8") } },
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
const errs = (res.errors || []).filter((e) => e.severity === "error");
if (errs.length) { console.error(errs); process.exit(1); }
const art = res.contracts["V.sol"]["SlhDsaVerifierSha"];
const iface = new Interface(art.abi), coder = AbiCoder.defaultAbiCoder();
const b32 = (h) => "0x" + h.padEnd(64, "0");
const caller = createAddressFromString("0x" + "11".repeat(20));
const SETS = ["eth_ordinary", "eth_high", "eth_extreme", "spx_h_best", "spx_ord_alt", "spx_x_alt", "slh_dsa_128s", "slh_dsa_128f"];
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  const call = async (addr, msg, sig, seed, root) => {
    const data = iface.encodeFunctionData("verify", ["0x" + msg, "0x" + sig, b32(seed), b32(root)]);
    const r = await evm.runCall({ caller, to: addr, data: hexToBytes(data), gasLimit: 30_000_000n });
    if (r.execResult.exceptionError) return false;
    return iface.decodeFunctionResult("verify", bytesToHex(r.execResult.returnValue))[0];
  };
  const flip = (hex, byte) => { const b = hexToBytes("0x" + hex); b[byte] ^= 0x01; return bytesToHex(b).slice(2); };
  let valid = 0, rejected = 0; const byField = {};
  for (const name of SETS) {
    const j = JSON.parse(fs.readFileSync(`vectors/${name}.json`));
    const dep = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object +
      coder.encode(Array(5).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw]).slice(2)), gasLimit: 30_000_000n });
    const addr = dep.createdAddress;
    for (let i = 0; i < j.sigs.length; i++) {
      if (!(await call(addr, j.msgs[i], j.sigs[i], j.pk_seed, j.pk_root))) throw new Error(`valid signature rejected: ${name} ${i}`);
      valid++;
    }
    const n = 16, hp = j.h / j.d, w = 1 << j.lgw;
    const len1 = Math.ceil(128 / j.lgw), len2 = Math.floor(Math.log2(len1 * (w - 1)) / j.lgw) + 1;
    const fors = n * j.k * (j.a + 1), layer = n * (len1 + len2 + hp);
    const fields = {
      "randomizer": [0, n - 1], "FORS leaf secret": [n, n + (j.k - 1) * (j.a + 1) * n],
      "FORS authentication node": [n + n, n + fors - 1], "WOTS chain value": [n + fors, n + fors + (j.d - 1) * layer],
      "hypertree authentication node": [n + fors + (len1 + len2) * n, n + fors + j.d * layer - 1] };
    for (let i = 0; i < Math.min(2, j.sigs.length); i++) {
      const cases = [];
      for (const [f, pos] of Object.entries(fields)) for (const p of pos) cases.push([f, j.msgs[i], flip(j.sigs[i], p), j.pk_seed, j.pk_root]);
      cases.push(["signature shortened", j.msgs[i], j.sigs[i].slice(0, -32), j.pk_seed, j.pk_root]);
      cases.push(["signature lengthened", j.msgs[i], j.sigs[i] + "00".repeat(16), j.pk_seed, j.pk_root]);
      cases.push(["message", flip(j.msgs[i], 0), j.sigs[i], j.pk_seed, j.pk_root]);
      cases.push(["PK.seed", j.msgs[i], j.sigs[i], flip(j.pk_seed, 0), j.pk_root]);
      cases.push(["PK.root", j.msgs[i], j.sigs[i], j.pk_seed, flip(j.pk_root, 15)]);
      for (const [f, m, s, sd, rt] of cases) {
        if (await call(addr, m, s, sd, rt)) throw new Error(`tampered signature accepted: ${name} ${i} ${f}`);
        byField[f] = (byField[f] || 0) + 1; rejected++;
      }
    }
  }
  const lines = ["field,rejected"].concat(Object.entries(byField).map(([f, k]) => `"${f}",${k}`));
  if (!process.env.MUTANT) fs.writeFileSync("results/tamper_spx_evm.csv", lines.join("\n") + "\n");
  console.log(`${valid} valid signatures verified; ${rejected} tampered signatures rejected on chain`);
})().catch((e) => { console.error(e); process.exit(1); });
