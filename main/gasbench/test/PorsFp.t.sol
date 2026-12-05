// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {PorsFpVerifierSha} from "../src/PorsFpVerifierSha.sol";

interface Vm {
    function readFile(string calldata) external view returns (string memory);
    function parseJsonUint(string calldata, string calldata) external pure returns (uint256);
    function parseJsonBytes(string calldata, string calldata) external pure returns (bytes memory);
    function parseJsonUintArray(string calldata, string calldata) external pure returns (uint256[] memory);
    function writeLine(string calldata, string calldata) external;
    function writeFile(string calldata, string calldata) external;
    function toString(uint256) external pure returns (string memory);
}

contract PorsFpTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    function _rejects(PorsFpVerifierSha v, bytes memory m, bytes memory s, bytes32 seed, bytes32 root) internal view returns (bool) {
        try v.verify(m, s, seed, root) returns (bool ok) { return !ok; } catch { return true; }
    }

    function _run(string memory name) internal {
        string memory j = vm.readFile(string.concat("vectors/", name, ".json"));
        PorsFpVerifierSha v = new PorsFpVerifierSha(
            vm.parseJsonUint(j, ".h"), vm.parseJsonUint(j, ".d"), vm.parseJsonUint(j, ".a"), vm.parseJsonUint(j, ".k"),
            vm.parseJsonUint(j, ".lgw"), vm.parseJsonUint(j, ".mmax"), vm.parseJsonUint(j, ".swn"));
        bytes32 seed = bytes32(vm.parseJsonBytes(j, ".pk_seed"));
        bytes32 root = bytes32(vm.parseJsonBytes(j, ".pk_root"));
        uint256[] memory calls = vm.parseJsonUintArray(j, ".verify_sha_calls");
        string memory out = string.concat("results/", name, "_sha256_opt.csv");
        vm.writeFile(out, "i,sha_calls,exec_gas,valid\n");
        for (uint256 i = 0; i < calls.length; i++) {
            bytes memory m = vm.parseJsonBytes(j, string.concat(".msgs[", vm.toString(i), "]"));
            bytes memory s = vm.parseJsonBytes(j, string.concat(".sigs[", vm.toString(i), "]"));
            uint256 g0 = gasleft();
            bool ok = v.verify(m, s, seed, root);
            uint256 used = g0 - gasleft();
            require(ok, "valid signature rejected");
            if (i < 2) {
                // quick tamper check at five fixed byte positions and the message; the field-by-field
                // negative tests are in tools/tamper_pfp.py and tools/tamper_pfp_evm.cjs
                uint256[5] memory pos = [uint256(3), 20, 16 + 16 * 3 + 5, s.length / 2, s.length - 1];
                for (uint256 q = 0; q < 5; q++) {
                    s[pos[q]] ^= 0x01;
                    require(_rejects(v, m, s, seed, root), "forged signature accepted");
                    s[pos[q]] ^= 0x01;
                }
                m[0] ^= 0x01;
                require(_rejects(v, m, s, seed, root), "wrong message accepted");
                m[0] ^= 0x01;
            }
            vm.writeLine(out, string.concat(vm.toString(i), ",", vm.toString(calls[i]), ",", vm.toString(used), ",", ok ? "1" : "0"));
        }
    }

    function test_pfp_ord() public { _run("pfp_ord"); }
    function test_pfp_h16() public { _run("pfp_h16"); }
    function test_pfp_h32() public { _run("pfp_h32"); }
    function test_pfp_h64() public { _run("pfp_h64"); }
    function test_pfp_h256() public { _run("pfp_h256"); }
    function test_pfp_x16() public { _run("pfp_x16"); }
    function test_pfp_x32() public { _run("pfp_x32"); }
    function test_pfp_x128() public { _run("pfp_x128"); }
}
