// SPDX-License-Identifier: MIT
pragma solidity ^0.8.23;

import "@account-abstraction/contracts/interfaces/IAccount.sol";
import "@account-abstraction/contracts/interfaces/PackedUserOperation.sol";

interface IHbsVerifier {
    function verify(bytes calldata msg_, bytes calldata sig, bytes32 pkSeed, bytes32 pkRoot) external view returns (bool);
}

/// @notice ERC-4337 v0.7 account for measuring a complete handleOps transaction around a hash-based verifier.
///         The key sits in storage (two cold SLOADs during validation, as for an account that can add, revoke
///         or rotate keys), validation is restricted to the EntryPoint, and execute() forwards one call.
///         Test code only: no key management functions, no replay protection beyond the EntryPoint nonce.
contract HbsAccount is IAccount {
    address public immutable ENTRY_POINT;
    address public immutable VERIFIER;
    bytes32 public pkSeed;
    bytes32 public pkRoot;

    constructor(address entryPoint, address verifier, bytes32 seed, bytes32 root) {
        ENTRY_POINT = entryPoint;
        VERIFIER = verifier;
        pkSeed = seed;
        pkRoot = root;
    }

    function validateUserOp(PackedUserOperation calldata op, bytes32 userOpHash, uint256 missingAccountFunds)
        external returns (uint256 validationData)
    {
        require(msg.sender == ENTRY_POINT, "not from EntryPoint");
        try IHbsVerifier(VERIFIER).verify(abi.encodePacked(userOpHash), op.signature, pkSeed, pkRoot) returns (bool ok) {
            validationData = ok ? 0 : 1;
        } catch {
            validationData = 1;
        }
        if (missingAccountFunds > 0) {
            (bool s,) = payable(msg.sender).call{value: missingAccountFunds}("");
            (s);
        }
    }

    function execute(address target, uint256 value, bytes calldata data) external {
        require(msg.sender == ENTRY_POINT, "not from EntryPoint");
        (bool ok, bytes memory ret) = target.call{value: value}(data);
        if (!ok) {
            assembly { revert(add(ret, 32), mload(ret)) }
        }
    }

    receive() external payable {}
}
