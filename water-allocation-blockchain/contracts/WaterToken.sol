// SPDX-License-Identifier: MIT
pragma solidity ^0.8.22;

import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/access/Ownable.sol";
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/token/ERC1155/ERC1155.sol";


/**
 * @title WaterToken
 * @dev ERC-1155 multi-token standard for water rights
 * Token ID encoding: (week * 1000) + (basin * 10) + quality
 */
contract WaterToken is ERC1155, Ownable {
    mapping(uint256 => string) private _tokenURIs;
    mapping(address => bool) public authorizedMinters;

    event TokenMinted(address indexed to, uint256 indexed tokenId, uint256 amount);
    event TokenBurned(address indexed from, uint256 indexed tokenId, uint256 amount);
    event MinterAuthorized(address indexed minter, bool status);

    constructor() ERC1155("https://api.watertoken.io/metadata/{id}.json") {}

    modifier onlyMinter() {
        require(
            authorizedMinters[_msgSender()] || _msgSender() == owner(),
            "WaterToken: caller is not authorized minter"
        );
        _;
    }

    function mint(
        address to,
        uint256 tokenId,
        uint256 amount
    ) external onlyMinter {
        require(to != address(0), "WaterToken: mint to zero address");
        _mint(to, tokenId, amount, "");
        emit TokenMinted(to, tokenId, amount);
    }

    function mintBatch(
        address to,
        uint256[] calldata tokenIds,
        uint256[] calldata amounts
    ) external onlyMinter {
        require(to != address(0), "WaterToken: mint to zero address");
        _mintBatch(to, tokenIds, amounts, "");
    }

    function burn(
        address from,
        uint256 tokenId,
        uint256 amount
    ) external {
        require(
            from == _msgSender() || isApprovedForAll(from, _msgSender()),
            "WaterToken: caller not owner nor approved"
        );
        _burn(from, tokenId, amount);
        emit TokenBurned(from, tokenId, amount);
    }

    function setAuthorizedMinter(address minter, bool authorized) external onlyOwner {
        require(minter != address(0), "WaterToken: zero address");
        authorizedMinters[minter] = authorized;
        emit MinterAuthorized(minter, authorized);
    }

    function setTokenURI(uint256 tokenId, string calldata newuri) external onlyOwner {
        _tokenURIs[tokenId] = newuri;
        emit URI(newuri, tokenId);
    }

    function uri(uint256 tokenId) public view override returns (string memory) {
        string memory tokenURI = _tokenURIs[tokenId];
        return bytes(tokenURI).length > 0 ? tokenURI : super.uri(tokenId);
    }
}
