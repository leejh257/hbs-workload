// Bytecode size and deployment gas of each verifier (Online Resource 1, Table S-deploy), for one parameter set each:
// the recommended high-volume set (20,2,12,14,8; S=205) where the family takes it, SLH-DSA-SHA2-128s for the
// SLH-DSA verifier. Compiled as the gas tools compile (solc via IR, optimizer 200 runs, Prague); deployment gas is the
// execution gas of the creation call in the EthereumJS EVM plus the transaction's intrinsic gas (21,000 + 32,000 for
// creation + calldata of the init code at 16 per non-zero and 4 per zero byte + EIP-3860 init-code words at 2).
// Usage (from gasbench/): node tools/deploy_cost.cjs > results/deploy_cost.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes } = require("@ethereumjs/util");
const { AbiCoder } = require("ethers");
const coder = AbiCoder.defaultAbiCoder();
const caller = createAddressFromString("0x" + "11".repeat(20));
const U = (n) => Array(n).fill("uint256");
const CASES = [
  ["SlhDsaVerifierSha", U(5), [63, 7, 12, 14, 4]],
  ["ForsCVerifierSha", U(7), [20, 2, 12, 14, 3, 205, 1]],
  ["PorsFpVerifierSha", U(7), [20, 2, 12, 14, 3, 134, 205]],
  ["PorsFpVerifierShaOpt", U(7), [20, 2, 12, 14, 3, 134, 205]],
  ["ForsCVerifierKeccak", U(7), [20, 2, 12, 14, 3, 205, 1]],
  ["PorsFpVerifierKeccak", U(7), [20, 2, 12, 14, 3, 134, 205]],
];
(async () => {
  console.log("verifier,runtime_bytes,initcode_bytes,deploy_exec_gas,deploy_tx_gas");
  for (const [name, types, args] of CASES) {
    const src = fs.readFileSync(`src/${name}.sol`, "utf8");
    const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity", sources: { "V.sol": { content: src } },
      settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
                  outputSelection: { "*": { "*": ["evm.bytecode.object", "evm.deployedBytecode.object"] } } } })));
    const art = res.contracts["V.sol"][name];
    const init = art.evm.bytecode.object + coder.encode(types, args).slice(2);
    const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
    const r = await evm.runCall({ caller, data: hexToBytes("0x" + init), gasLimit: 30_000_000n });
    if (r.execResult.exceptionError) throw new Error(name + " did not deploy");
    const b = hexToBytes("0x" + init);
    let cd = 0; for (const x of b) cd += x ? 16 : 4;
    const tx = 21000 + 32000 + cd + 2 * Math.ceil(b.length / 32) + Number(r.execResult.executionGasUsed);
    console.log(`${name},${art.evm.deployedBytecode.object.length / 2},${b.length},${r.execResult.executionGasUsed},${tx}`);
  }
})();
