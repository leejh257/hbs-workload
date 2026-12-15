// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @notice Minimal ERC-4337 (EntryPoint v0.7 PackedUserOperation) account used only to measure the gas that an
///         account adds around a hash-based verifier: decoding the user operation, copying the signature into
///         the call to a separate verifier contract (cold on first access), and the call itself.
interface IHbsVerifier {
    function verify(bytes calldata msg_, bytes calldata sig, bytes32 pkSeed, bytes32 pkRoot) external view returns (bool);
}

struct PackedUserOperation {
    address sender;
    uint256 nonce;
    bytes initCode;
    bytes callData;
    bytes32 accountGasLimits;
    uint256 preVerificationGas;
    bytes32 gasFees;
    bytes paymasterAndData;
    bytes signature;
}

contract MinimalAccount {
    address public immutable VERIFIER;
    bytes32 public immutable PK_SEED;
    bytes32 public immutable PK_ROOT;

    constructor(address verifier, bytes32 pkSeed, bytes32 pkRoot) {
        VERIFIER = verifier;
        PK_SEED = pkSeed;
        PK_ROOT = pkRoot;
    }

    /// @return validationData 0 on success, 1 (SIG_VALIDATION_FAILED) otherwise; a verifier revert counts as failure
    function validateUserOp(PackedUserOperation calldata op, bytes32 userOpHash, uint256) external view returns (uint256) {
        try IHbsVerifier(VERIFIER).verify(abi.encodePacked(userOpHash), op.signature, PK_SEED, PK_ROOT) returns (bool ok) {
            return ok ? 0 : 1;
        } catch {
            return 1;
        }
    }
}
