// SPDX-License-Identifier: MIT
pragma solidity ^0.8.23;

import "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/// @notice ERC-20 used as the target of the user operation's call (a token transfer, the commonest wallet action).
contract TestToken is ERC20 {
    constructor(address holder) ERC20("Test", "TST") { _mint(holder, 1e24); }
}
