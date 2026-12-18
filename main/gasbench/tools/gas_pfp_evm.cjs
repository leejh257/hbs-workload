// Execution gas of W+C_P+FP verification in the EthereumJS EVM (Prague), without Foundry or anvil.
// Compiles src/PorsFpVerifierSha.sol as tools/tamper_pfp_evm.cjs does, calls verify() from an EOA for
// every signature of the given vector files, and prints the execution gas of each call. For the sets
// measured with anvil (results/onchain_pfp.csv) it equals receipt gas minus base and calldata cost.
// Usage (from gasbench/): node tools/gas_pfp_evm.cjs vectors/pfp_ord.json [...]  > results/<name>.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");
const IMPL = process.env.PFP_IMPL || "PorsFpVerifierSha";   // PFP_IMPL=PorsFpVerifierShaOpt for the optimized verifier
const src = fs.readFileSync(`src/${IMPL}.sol`, "utf8");
const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity",
  sources: { "V.sol": { content: src } },
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
const art = res.contracts["V.sol"][IMPL];
const iface = new Interface(art.abi), coder = AbiCoder.defaultAbiCoder();
const b32 = (h) => "0x" + h.padEnd(64, "0");
const caller = createAddressFromString("0x" + "11".repeat(20));
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  console.log("set,i,exec_gas,valid");
  for (const f of process.argv.slice(2)) {
    const j = JSON.parse(fs.readFileSync(f));
    const args = coder.encode(Array(7).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw, j.mmax, j.swn]).slice(2);
    const dep = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + args), gasLimit: 30_000_000n });
    // warm-up call: a transaction's target is warm (EIP-2929), a bare first runCall is not
    await evm.runCall({ caller, to: dep.createdAddress, data: hexToBytes(iface.encodeFunctionData("verify",
      ["0x" + j.msgs[0], "0x" + j.sigs[0], b32(j.pk_seed), b32(j.pk_root)])), gasLimit: 30_000_000n });
    for (let i = 0; i < j.sigs.length; i++) {
      const data = iface.encodeFunctionData("verify", ["0x" + j.msgs[i], "0x" + j.sigs[i], b32(j.pk_seed), b32(j.pk_root)]);
      const r = await evm.runCall({ caller, to: dep.createdAddress, data: hexToBytes(data), gasLimit: 30_000_000n });
      const ok = !r.execResult.exceptionError && r.execResult.returnValue.length > 0 && iface.decodeFunctionResult("verify", bytesToHex(r.execResult.returnValue))[0];
      console.log(`${j.name},${i},${r.execResult.executionGasUsed},${ok ? 1 : 0}`);
    }
  }
})();
