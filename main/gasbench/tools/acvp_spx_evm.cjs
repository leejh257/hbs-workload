// Runs the NIST ACVP SLH-DSA sigVer test cases (usnistgov/ACVP-Server, SLH-DSA-sigVer-FIPS205/internalProjection.json,
// SHA2-128s and SHA2-128f, internal and external pure interfaces; prepared by tools/acvp_prepare.py) through the
// SLH-DSA EVM verifier and compares its verdict with the expected one.
// Usage (from gasbench/): node tools/acvp_spx_evm.cjs vectors/acvp/slhdsa_sigver.json > results/acvp_spx_evm.csv
const fs = require("fs");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex } = require("@ethereumjs/util");
const { AbiCoder, Interface } = require("ethers");
const src = fs.readFileSync("src/SlhDsaVerifierSha.sol", "utf8");
const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity", sources: { "V.sol": { content: src } },
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } })));
const art = res.contracts["V.sol"]["SlhDsaVerifierSha"];
const iface = new Interface(art.abi), coder = AbiCoder.defaultAbiCoder();
const b32 = (h) => "0x" + h.padEnd(64, "0");
const caller = createAddressFromString("0x" + "11".repeat(20));
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  const T = JSON.parse(fs.readFileSync(process.argv[2]));
  const deployed = {};
  console.log("set,interface,tcId,expected,evm_verdict,agree,reason");
  for (const t of T) {
    const key = [t.h, t.d, t.a, t.k, t.lgw].join(",");
    if (!deployed[key]) {
      const args = coder.encode(Array(5).fill("uint256"), [t.h, t.d, t.a, t.k, t.lgw]).slice(2);
      deployed[key] = (await evm.runCall({ caller, data: hexToBytes("0x" + art.evm.bytecode.object + args), gasLimit: 30_000_000n })).createdAddress;
    }
    const data = iface.encodeFunctionData("verify", ["0x" + t.msg, "0x" + t.sig, b32(t.pk_seed), b32(t.pk_root)]);
    const r = await evm.runCall({ caller, to: deployed[key], data: hexToBytes(data), gasLimit: 30_000_000n });
    let ok = 0;
    if (!r.execResult.exceptionError) { try { ok = iface.decodeFunctionResult("verify", bytesToHex(r.execResult.returnValue))[0] ? 1 : 0; } catch (e) { ok = 0; } }
    console.log(`${t.set},${t.iface},${t.tcId},${t.expected},${ok},${ok === t.expected ? 1 : 0},"${t.reason}"`);
  }
})();
