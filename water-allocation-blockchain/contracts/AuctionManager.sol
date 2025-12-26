// SPDX-License-Identifier: MIT
pragma solidity ^0.8.22;
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/access/Ownable.sol";
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/token/ERC1155/ERC1155.sol";



import "./WaterToken.sol";

/**
 * @title AuctionManager
 * @dev Sealed-bid commit-reveal auction for water tokens
 * Optimized to avoid stack-too-deep errors
 */
contract AuctionManager is Ownable {
    WaterToken public immutable waterToken;

    enum Phase {
        NotStarted,
        Commit,
        Reveal,
        Settled
    }

    struct Bid {
        bytes32 commitment;
        uint256 amount;
        uint256 price;
        bool revealed;
        bool isBuy;
        bool awarded;
    }

    struct Auction {
        uint256 tokenId;
        uint256 commitEnd;
        uint256 revealEnd;
        Phase phase;
        uint256 clearingPrice;
        bool settled;
    }

    // Storage
    mapping(uint256 => Auction) public auctions;
    mapping(uint256 => address[]) private _bidders;
    mapping(uint256 => mapping(address => Bid)) private _bids;

    // Events
    event AuctionCreated(
        uint256 indexed auctionId,
        uint256 indexed tokenId,
        uint256 commitEnd,
        uint256 revealEnd
    );
    event BidCommitted(uint256 indexed auctionId, address indexed bidder);
    event BidRevealed(
        uint256 indexed auctionId,
        address indexed bidder,
        uint256 amount,
        uint256 price
    );
    event AuctionSettled(uint256 indexed auctionId, uint256 clearingPrice);

    constructor(address _waterToken) {
        require(_waterToken != address(0), "AuctionManager: zero address");
        waterToken = WaterToken(_waterToken);
    }

    /**
     * @dev Create new auction
     */
    function createAuction(
        uint256 auctionId,
        uint256 tokenId,
        uint256 commitDuration,
        uint256 revealDuration
    ) external onlyOwner {
        Auction storage auction = auctions[auctionId];
        require(auction.phase == Phase.NotStarted, "AuctionManager: exists");

        auction.tokenId = tokenId;
        auction.commitEnd = block.timestamp + commitDuration;
        auction.revealEnd = block.timestamp + commitDuration + revealDuration;
        auction.phase = Phase.Commit;

        emit AuctionCreated(
            auctionId,
            tokenId,
            auction.commitEnd,
            auction.revealEnd
        );
    }

    /**
     * @dev Commit sealed bid
     */
    function commitBid(uint256 auctionId, bytes32 commitment) external {
        Auction storage auction = auctions[auctionId];
        require(auction.phase == Phase.Commit, "AuctionManager: not commit phase");
        require(block.timestamp < auction.commitEnd, "AuctionManager: commit ended");

        Bid storage bid = _bids[auctionId][_msgSender()];
        require(bid.commitment == bytes32(0), "AuctionManager: already committed");

        bid.commitment = commitment;
        _bidders[auctionId].push(_msgSender());

        emit BidCommitted(auctionId, _msgSender());
    }

    /**
     * @dev Reveal committed bid
     */
    function revealBid(
        uint256 auctionId,
        uint256 amount,
        uint256 price,
        bool isBuy,
        string calldata nonce
    ) external {
        Auction storage auction = auctions[auctionId];
        _checkRevealPhase(auction);

        Bid storage bid = _bids[auctionId][_msgSender()];
        require(bid.commitment != bytes32(0), "AuctionManager: no commitment");
        require(!bid.revealed, "AuctionManager: already revealed");

        bytes32 hash = keccak256(abi.encodePacked(amount, price, isBuy, nonce));
        require(hash == bid.commitment, "AuctionManager: invalid reveal");

        bid.amount = amount;
        bid.price = price;
        bid.isBuy = isBuy;
        bid.revealed = true;

        if (auction.phase == Phase.Commit) {
            auction.phase = Phase.Reveal;
        }

        emit BidRevealed(auctionId, _msgSender(), amount, price);
    }

    /**
     * @dev Settle auction and award tokens
     */
    function settleAuction(uint256 auctionId, uint256 clearingPrice)
        external
        onlyOwner
    {
        Auction storage auction = auctions[auctionId];
        require(block.timestamp >= auction.revealEnd, "AuctionManager: reveal ongoing");
        require(!auction.settled, "AuctionManager: already settled");

        auction.clearingPrice = clearingPrice;
        auction.settled = true;
        auction.phase = Phase.Settled;

        _awardWinners(auctionId, auction.tokenId, clearingPrice);

        emit AuctionSettled(auctionId, clearingPrice);
    }

    /**
     * @dev Internal: Award tokens to winning bidders
     */
    function _awardWinners(
        uint256 auctionId,
        uint256 tokenId,
        uint256 clearingPrice
    ) private {
        address[] memory bidders = _bidders[auctionId];
        for (uint256 i = 0; i < bidders.length; ) {
            address bidder = bidders[i];
            Bid storage bid = _bids[auctionId][bidder];

            if (bid.revealed && bid.isBuy && bid.price >= clearingPrice) {
                waterToken.mint(bidder, tokenId, bid.amount);
                bid.awarded = true;
            }

            unchecked {
                ++i;
            }
        }
    }

    /**
     * @dev Internal: Check reveal phase timing
     */
    function _checkRevealPhase(Auction storage auction) private view {
        require(
            block.timestamp >= auction.commitEnd,
            "AuctionManager: commit ongoing"
        );
        require(
            block.timestamp < auction.revealEnd,
            "AuctionManager: reveal ended"
        );
    }

    /**
     * @dev View functions
     */
    function getBid(uint256 auctionId, address bidder)
        external
        view
        returns (
            bytes32 commitment,
            uint256 amount,
            uint256 price,
            bool revealed,
            bool isBuy,
            bool awarded
        )
    {
        Bid storage bid = _bids[auctionId][bidder];
        return (
            bid.commitment,
            bid.amount,
            bid.price,
            bid.revealed,
            bid.isBuy,
            bid.awarded
        );
    }

    function getBidders(uint256 auctionId)
        external
        view
        returns (address[] memory)
    {
        return _bidders[auctionId];
    }

    function computeCommitment(
        uint256 amount,
        uint256 price,
        bool isBuy,
        string calldata nonce
    ) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(amount, price, isBuy, nonce));
    }
}
