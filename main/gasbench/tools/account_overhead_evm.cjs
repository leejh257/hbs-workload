// Gas that a minimal ERC-4337 account adds to hash-based verification (EthereumJS EVM, Prague).
// Uses the first signature of each W+C / W+C_F+C / PORS+FP vector (a 32-byte message, as a user-operation hash).
// Measures (a) verify() called directly by an EOA and (b) validateUserOp() of src/test/MinimalAccount.sol, which
// decodes the user operation and calls the separate verifier contract; both with the verifier warm. A verifier
// contract first touched in the transaction adds the EIP-2929 cold-access surcharge of 2,500 gas.
// Usage (from gasbench/): node tools/account_overhead_evm.cjs > results/account_overhead.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");
const comp = (files) => JSON.parse(solc.compile(JSON.stringify({ language: "Solidity",
  sources: Object.fromEntries(files.map((f) => [f, { content: fs.readFileSync("src/" + f, "utf8") }])),
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
const res = comp(["ForsCVerifierSha.sol", "PorsFpVerifierSha.sol", "test/MinimalAccount.sol"]);
const V = { fc: res.contracts["ForsCVerifierSha.sol"]["ForsCVerifierSha"], pf: res.contracts["PorsFpVerifierSha.sol"]["PorsFpVerifierSha"] };
const A = res.contracts["test/MinimalAccount.sol"]["MinimalAccount"];
const vi = new Interface(V.fc.abi), ai = new Interface(A.abi), coder = AbiCoder.defaultAbiCoder();
const b32 = (h) => "0x" + h.padEnd(64, "0");
const caller = createAddressFromString("0x" + "11".repeat(20));
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  console.log("set,family,siglen,i,direct_gas,account_gas,overhead,valid");
  for (const f of fs.readdirSync("vectors").filter((f) => /^(fc|wc|pfp)_[a-z0-9]+\.json$/.test(f)).sort()) {
    const j = JSON.parse(fs.readFileSync("vectors/" + f));
    const pfp = j.family === "W+C_P+FP";
    const art = pfp ? V.pf : V.fc;
    const args = pfp ? coder.encode(Array(7).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw, j.mmax, j.swn])
                     : coder.encode(Array(7).fill("uint256"), [j.h, j.d, j.a, j.k, j.lgw, j.swn, j.forsc]);
    const dv = await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + args.slice(2)), gasLimit: 30_000_000n });
    const da = await evm.runCall({ caller, data: hexToBytes("0x" + A.evm.bytecode.object +
      coder.encode(["address", "bytes32", "bytes32"], [dv.createdAddress.toString(), b32(j.pk_seed), b32(j.pk_root)]).slice(2)), gasLimit: 30_000_000n });
    for (let i = 0; i < 1; i++) {
      const vdata = vi.encodeFunctionData("verify", ["0x" + j.msgs[i], "0x" + j.sigs[i], b32(j.pk_seed), b32(j.pk_root)]);
      await evm.runCall({ caller, to: dv.createdAddress, data: hexToBytes(vdata), gasLimit: 30_000_000n });   // warm, as in a transaction
      const r1 = await evm.runCall({ caller, to: dv.createdAddress, data: hexToBytes(vdata), gasLimit: 30_000_000n });
      const op = [da.createdAddress.toString(), 0, "0x", "0x", "0x" + "00".repeat(32), 0, "0x" + "00".repeat(32), "0x", "0x" + j.sigs[i]];
      const adata = ai.encodeFunctionData("validateUserOp", [op, "0x" + j.msgs[i], 0]);
      await evm.runCall({ caller, to: da.createdAddress, data: hexToBytes(adata), gasLimit: 30_000_000n });      // warm account
      const r2 = await evm.runCall({ caller, to: da.createdAddress, data: hexToBytes(adata), gasLimit: 30_000_000n });
      const vd = ai.decodeFunctionResult("validateUserOp", bytesToHex(r2.execResult.returnValue))[0];
      const g1 = r1.execResult.executionGasUsed, g2 = r2.execResult.executionGasUsed;
      console.log(`${j.name},${j.family},${j.siglen},${i},${g1},${g2},${g2 - g1},${vd === 0n ? 1 : 0}`);
    }
  }
})().catch((e) => { console.error(e); process.exit(1); });
