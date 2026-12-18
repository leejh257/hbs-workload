// Execution gas of LMS/HSS verification (src/LmsVerifierSha.sol) in the EthereumJS EVM, as tools/gas_pfp_evm.cjs
// measures the other verifiers: deploy for the vector's parameters, one warm-up call, then every signature; and the
// same signature with one byte flipped, which must be rejected (column valid = 0 for those rows, kind = tampered).
// Usage (from gasbench/): node tools/gas_lms_evm.cjs vectors/lms_*.json > results/lms_evm_gas.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");
const src = fs.readFileSync("src/LmsVerifierSha.sol", "utf8");
const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity", sources: { "V.sol": { content: src } },
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
if (res.errors) for (const e of res.errors) if (e.severity === "error") { console.error(e.formattedMessage); process.exit(1); }
const art = res.contracts["V.sol"]["LmsVerifierSha"];
const iface = new Interface(art.abi), coder = AbiCoder.defaultAbiCoder();
const caller = createAddressFromString("0x" + "11".repeat(20));
const b32 = (h) => "0x" + h.padEnd(64, "0");
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  console.log("set,i,kind,exec_gas,valid");
  for (const f of process.argv.slice(2)) {
    const j = JSON.parse(fs.readFileSync(f));
    const args = coder.encode(Array(6).fill("uint256"), [j.n, j.lgw, j.h, j.levels, j.otstype, j.lmstype]).slice(2);
    const dep = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + args), gasLimit: 30_000_000n });
    if (dep.execResult.exceptionError) throw new Error("deploy failed " + j.name);
    const call = async (m, s, I, r) => {
      const data = iface.encodeFunctionData("verify", ["0x" + m, "0x" + s, "0x" + I, b32(r)]);
      const x = await evm.runCall({ caller, to: dep.createdAddress, data: hexToBytes(data), gasLimit: 30_000_000n });
      const ok = !x.execResult.exceptionError && x.execResult.returnValue.length > 0 &&
                 iface.decodeFunctionResult("verify", bytesToHex(x.execResult.returnValue))[0];
      if (process.env.DBG) console.error(x.execResult.exceptionError, bytesToHex(x.execResult.returnValue));
      return [x.execResult.executionGasUsed, ok ? 1 : 0];
    };
    await call(j.msgs[0], j.sigs[0], j.I[0], j.root[0]);          // warm-up
    for (let i = 0; i < j.sigs.length; i++) {
      const [g, ok] = await call(j.msgs[i], j.sigs[i], j.I[i], j.root[i]);
      console.log(`${j.name},${i},valid,${g},${ok}`);
      for (const pos of [10, Math.floor(j.sigs[i].length / 4), j.sigs[i].length - 6]) {   // C, a chain value, a path node
        const s = j.sigs[i].split(""); s[pos] = s[pos] === "0" ? "1" : "0";
        const [g2, ok2] = await call(j.msgs[i], s.join(""), j.I[i], j.root[i]);
        console.log(`${j.name},${i},tampered,${g2},${ok2}`);
      }
    }
  }
})();
