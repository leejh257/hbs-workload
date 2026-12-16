// A complete ERC-4337 v0.7 handleOps transaction around a hash-based verifier (EthereumJS EVM, Prague).
// EntryPoint v0.7 (@account-abstraction/contracts 0.7.0), src/test/HbsAccount.sol (key in storage, deposit
// prefunded) and one user operation whose callData transfers an ERC-20 token (src/test/TestToken.sol).
// Two phases, because the signature covers the user-operation hash and the signer is Python:
//   node tools/handleops_evm.cjs hash CFG.json   -> prints the user-operation hash
//   node tools/handleops_evm.cjs run  CFG.json   -> CFG.json holds "sig"; prints one CSV line
// Deployment is deterministic, so both phases see the same addresses and hash.
// The transaction is replayed on a fresh copy of the state so that every account but the EntryPoint is cold.
// STEADY=1: steady state. A first user operation (nonce 0) is executed and committed, so that the account's
// EntryPoint nonce, the token recipient's balance and the beneficiary already exist; the measured transaction is
// a second operation (nonce 1). "hash" then prints both hashes, and CFG.json must hold "sig" and "sig2". The output
// also gives the gas after the refund (EIP-3529: at most a fifth of the gas used), which the calldata floor uses.
const fs = require("fs"), path = require("path");
const solc = require("solc");
const { createEVM } = require("@ethereumjs/evm");
const { Common, Mainnet, Hardfork } = require("@ethereumjs/common");
const { createAddressFromString, hexToBytes, bytesToHex, Account } = require("@ethereumjs/util");
const { AbiCoder, Interface, solidityPacked, zeroPadValue, toBeHex } = require("ethers");
const NM = process.env.NODE_PATH.split(":")[0];
const findImports = (p) => {
  for (const base of ["src/", NM + "/"]) if (fs.existsSync(base + p)) return { contents: fs.readFileSync(base + p, "utf8") };
  return { error: "not found " + p };
};
const sources = { "ForsCVerifierSha.sol": 0, "PorsFpVerifierSha.sol": 0, "test/HbsAccount.sol": 0, "test/TestToken.sol": 0,
                  "@account-abstraction/contracts/core/EntryPoint.sol": 0 };
const res = JSON.parse(solc.compile(JSON.stringify({ language: "Solidity",
  sources: Object.fromEntries(Object.keys(sources).map((f) => [f, { content: findImports(f).contents }])),
  settings: { viaIR: true, optimizer: { enabled: true, runs: 200 }, evmVersion: "prague",
              outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } } }), { import: findImports }));
for (const e of res.errors || []) if (e.severity === "error") { console.error(e.formattedMessage); process.exit(2); }
const C = (f, n) => res.contracts[f][n];
const EP = C("@account-abstraction/contracts/core/EntryPoint.sol", "EntryPoint");
const ACC = C("test/HbsAccount.sol", "HbsAccount"), TOK = C("test/TestToken.sol", "TestToken");
const coder = AbiCoder.defaultAbiCoder();
const [mode, cfgPath] = process.argv.slice(2);
const j = JSON.parse(fs.readFileSync(cfgPath));
const pfp = j.family === "W+C_P+FP";
const V = pfp ? C("PorsFpVerifierSha.sol", "PorsFpVerifierSha") : C("ForsCVerifierSha.sol", "ForsCVerifierSha");
const vargs = pfp ? [j.h, j.d, j.a, j.k, j.lgw, j.mmax, j.swn] : [j.h, j.d, j.a, j.k, j.lgw, j.swn, j.forsc];
const b32 = (h) => "0x" + h.padEnd(64, "0");
const bundler = createAddressFromString("0x" + "11".repeat(20));
const beneficiary = "0x" + "22".repeat(20), recipient = "0x" + "33".repeat(20);
const epI = new Interface(EP.abi), accI = new Interface(ACC.abi), tokI = new Interface(TOK.abi);
(async () => {
  const evm = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }) });
  await evm.stateManager.putAccount(bundler, new Account(0n, 10n ** 24n));
  const deploy = async (art, types, vals) => {
    const r = await evm.runCall({ caller: bundler, data: hexToBytes("0x" + art.evm.bytecode.object + coder.encode(types, vals).slice(2)), gasLimit: 60_000_000n });
    if (r.execResult.exceptionError) throw new Error("deploy failed " + r.execResult.exceptionError.error);
    return r.createdAddress;
  };
  const ep = await deploy(EP, [], []);
  const ver = await deploy(V, Array(7).fill("uint256"), vargs);
  const acc = await deploy(ACC, ["address", "address", "bytes32", "bytes32"], [ep.toString(), ver.toString(), b32(j.pk_seed), b32(j.pk_root)]);
  const tok = await deploy(TOK, ["address"], [acc.toString()]);
  const call = async (to, data, value = 0n) => {
    const r = await evm.runCall({ caller: bundler, to, data: hexToBytes(data), value, gasLimit: 60_000_000n });
    if (r.execResult.exceptionError) throw new Error("call failed " + r.execResult.exceptionError.error);
    return r;
  };
  await call(ep, epI.encodeFunctionData("depositTo", [acc.toString()]), 10n ** 18n);
  // the beneficiary is an existing account (a bundler's), so paying it is not a new-account transfer (EIP-2929/161)
  await evm.stateManager.putAccount(createAddressFromString(beneficiary), new Account(0n, 1n));
  const inner = tokI.encodeFunctionData("transfer", [recipient, 10n ** 18n]);
  const callData = accI.encodeFunctionData("execute", [tok.toString(), 0, inner]);
  const vgl = BigInt(j.verification_gas_limit || 3_000_000), cgl = 100_000n, pvg = 100_000n;
  const steady = process.env.STEADY === "1";
  const op = { sender: acc.toString(), nonce: steady ? 1n : 0n, initCode: "0x", callData,
               accountGasLimits: solidityPacked(["uint128", "uint128"], [vgl, cgl]), preVerificationGas: pvg,
               gasFees: solidityPacked(["uint128", "uint128"], [1n, 1n]), paymasterAndData: "0x", signature: "0x" };
  const opArr = (o) => [o.sender, o.nonce, o.initCode, o.callData, o.accountGasLimits, o.preVerificationGas, o.gasFees, o.paymasterAndData, o.signature];
  const hashOf = async (o) => epI.decodeFunctionResult("getUserOpHash",
    bytesToHex((await call(ep, epI.encodeFunctionData("getUserOpHash", [opArr(o)]))).execResult.returnValue))[0];
  const op0 = { ...op, nonce: 0n };
  const hash = await hashOf(op);
  if (mode === "hash") { console.log(steady ? (await hashOf(op0)).slice(2) + " " + hash.slice(2) : hash.slice(2)); return; }
  if (steady) {   // first operation, committed to the state
    op0.signature = "0x" + j.sig;
    const r0 = await evm.runCall({ caller: bundler, origin: bundler, to: ep, gasPrice: 1n, gasLimit: 60_000_000n,
                                   data: hexToBytes(epI.encodeFunctionData("handleOps", [[opArr(op0)], beneficiary])) });
    if (r0.execResult.exceptionError) throw new Error("first operation failed");
  }
  op.signature = "0x" + (steady ? j.sig2 : j.sig);
  const data = epI.encodeFunctionData("handleOps", [[opArr(op)], beneficiary]);
  // fresh state copy: a transaction starts with only its sender, target and the precompiles warm
  const sm = await evm.stateManager.shallowCopy();
  const evm2 = await createEVM({ common: new Common({ chain: Mainnet, hardfork: Hardfork.Prague }), stateManager: sm });
  // EIP-2929: the precompiles (0x01 to 0x11) are warm at the start of every transaction; runCall does not add them
  for (let i = 1; i <= 0x11; i++) evm2.journal.addAlwaysWarmAddress(i.toString(16).padStart(40, "0"));
  const r = await evm2.runCall({ caller: bundler, origin: bundler, to: ep, data: hexToBytes(data), gasLimit: 60_000_000n, gasPrice: 1n });
  let ok = !r.execResult.exceptionError;
  let failed = null;
  for (const lg of r.execResult.logs || []) {
    try { const ev = epI.parseLog({ topics: lg[1].map(bytesToHex), data: bytesToHex(lg[2]) });
          if (ev && ev.name === "UserOperationEvent") failed = !ev.args.success; } catch (e) {}
  }
  // validation alone: direct verifier call on the same signature, warm verifier, as in tools/gas_*_evm.cjs
  const vI = new Interface(V.abi);
  const vdata = vI.encodeFunctionData("verify", [hash, op.signature, b32(j.pk_seed), b32(j.pk_root)]);
  await evm.runCall({ caller: bundler, to: ver, data: hexToBytes(vdata), gasLimit: 60_000_000n });
  const rv = await evm.runCall({ caller: bundler, to: ver, data: hexToBytes(vdata), gasLimit: 60_000_000n });
  const vok = vI.decodeFunctionResult("verify", bytesToHex(rv.execResult.returnValue))[0];
  const cd = hexToBytes(data); const zeros = cd.filter((b) => b === 0).length;
  const userop = hexToBytes(coder.encode(["tuple(address,uint256,bytes,bytes,bytes32,uint256,bytes32,bytes,bytes)"], [opArr(op)]));
  const used = r.execResult.executionGasUsed, refund = r.execResult.gasRefund || 0n;
  const net = used - (refund < used / 5n ? refund : used / 5n);
  console.log(["name", "family", "siglen", "handleops_exec_gas", "verify_exec_gas", "calldata_bytes", "calldata_zero_bytes",
               "userop_bytes", "callData_bytes", "tx_ok", "op_success", "sig_valid"].concat(steady ? ["refund", "handleops_exec_gas_net"] : []).join(","));
  console.log([j.name, j.family, j.sig.length / 2, used, rv.execResult.executionGasUsed, cd.length, zeros,
               userop.length, hexToBytes(callData).length, ok ? 1 : 0, failed === false ? 1 : 0, vok ? 1 : 0]
              .concat(steady ? [refund, net] : []).join(","));
})().catch((e) => { console.error(e); process.exit(1); });
