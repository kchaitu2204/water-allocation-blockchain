
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.22;
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/token/ERC721/ERC721.sol";
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/access/Ownable.sol";
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/utils/Counters.sol";

/**
 * @title DebtNote
 * @dev ERC-721 Debt Resolution Notes for Water Allocation System
 * Represents unfulfilled water allocation promises during scarcity periods
 * Can be redeemed during recovery periods to restore fairness
 */
contract DebtNote is ERC721, Ownable {
    using Counters for Counters.Counter;

    // Counter for token IDs
    Counters.Counter private _tokenIdCounter;

    // Debt note structure
    struct DebtNoteRecord {
        address debtor;
        uint256 waterQuantity;
        uint256 issuedWeek;
        uint256 dueWeek;
        string reason;
        bytes32 allocationHash;
        bool redeemed;
        uint256 redeemedWeek;
    }

    // Mapping of token ID to debt note details
    mapping(uint256 => DebtNoteRecord) public debtNotes;

    // Mapping of user address to their debt note token IDs
    mapping(address => uint256[]) public userDebtNotes;

    // Tracking metrics
    uint256 public totalDebtIssued;
    uint256 public totalDebtRedeemed;

    // Events
    event DebtNoteIssued(
        uint256 indexed tokenId,
        address indexed debtor,
        uint256 waterQuantity,
        uint256 issuedWeek,
        uint256 dueWeek
    );

    event DebtNoteRedeemed(
        uint256 indexed tokenId,
        address indexed debtor,
        uint256 waterQuantity,
        uint256 redeemedWeek
    );

    /**
     * @dev Constructor initializes ERC721 with name and symbol
     * @param name_ Token name (e.g., "WaterDebtNote")
     * @param symbol_ Token symbol (e.g., "WDN")
     */
    constructor(
        string memory name_,
        string memory symbol_
    ) ERC721(name_, symbol_) {}

    /**
     * @dev Issue a debt note for unmet water allocation
     * @param debtor Address of user who experienced shortfall
     * @param waterQuantity Amount of water owed (in m³)
     * @param issuedWeek Week when debt was issued
     * @param dueWeek Week when debt can be redeemed
     * @param reason Reason for debt (e.g., "scarcity_shortfall")
     * @param allocationHash Hash of original allocation data
     */
    function issueDebtNote(
        address debtor,
        uint256 waterQuantity,
        uint256 issuedWeek,
        uint256 dueWeek,
        string memory reason,
        bytes32 allocationHash
    ) external onlyOwner returns (uint256) {
        require(debtor != address(0), "Invalid debtor address");
        require(waterQuantity > 0, "Quantity must be positive");
        require(dueWeek > issuedWeek, "Due week must be after issued week");

        // Mint new token
        uint256 tokenId = _tokenIdCounter.current();
        _tokenIdCounter.increment();

        // Create debt record
        debtNotes[tokenId] = DebtNoteRecord({
            debtor: debtor,
            waterQuantity: waterQuantity,
            issuedWeek: issuedWeek,
            dueWeek: dueWeek,
            reason: reason,
            allocationHash: allocationHash,
            redeemed: false,
            redeemedWeek: 0
        });

        // Track user's debt notes
        userDebtNotes[debtor].push(tokenId);

        // Update metrics
        totalDebtIssued += waterQuantity;

        // Mint token to debtor
        _safeMint(debtor, tokenId);

        emit DebtNoteIssued(tokenId, debtor, waterQuantity, issuedWeek, dueWeek);

        return tokenId;
    }

    /**
     * @dev Redeem a debt note (owner redeems on behalf of holder during recovery)
     * @param tokenId ID of debt note to redeem
     * @param currentWeek Current week (must be >= dueWeek)
     */
    function redeemDebtNote(
        uint256 tokenId,
        uint256 currentWeek
    ) external onlyOwner {
        require(_exists(tokenId), "Debt note does not exist");

        DebtNoteRecord storage record = debtNotes[tokenId];
        require(!record.redeemed, "Debt note already redeemed");
        require(
            currentWeek >= record.dueWeek,
            "Debt note not yet due for redemption"
        );

        // Mark as redeemed
        record.redeemed = true;
        record.redeemedWeek = currentWeek;

        // Update metrics
        totalDebtRedeemed += record.waterQuantity;

        emit DebtNoteRedeemed(
            tokenId,
            record.debtor,
            record.waterQuantity,
            currentWeek
        );
    }

    /**
     * @dev Get all unredeemed debt notes for a user
     * @param user Address of user
     * @return Array of unredeemed token IDs
     */
    function getUserUnredemedDebts(
        address user
    ) external view returns (uint256[] memory) {
        uint256[] memory userNotes = userDebtNotes[user];
        uint256[] memory unredeemed = new uint256[](userNotes.length);
        uint256 count = 0;

        for (uint256 i = 0; i < userNotes.length; i++) {
            if (!debtNotes[userNotes[i]].redeemed) {
                unredeemed[count] = userNotes[i];
                count++;
            }
        }

        // Resize array to actual count
        uint256[] memory result = new uint256[](count);
        for (uint256 i = 0; i < count; i++) {
            result[i] = unredeemed[i];
        }

        return result;
    }

    /**
     * @dev Get redemption metrics
     * @return issued Total water debt issued (m³)
     * @return redeemed Total water debt redeemed (m³)
     * @return pending Unredeemed debt (m³)
     * @return rate Redemption rate as percentage
     */
    function getRedemptionMetrics()
        external
        view
        returns (uint256 issued, uint256 redeemed, uint256 pending, uint256 rate)
    {
        issued = totalDebtIssued;
        redeemed = totalDebtRedeemed;
        pending = issued > redeemed ? issued - redeemed : 0;
        rate = issued > 0 ? (redeemed * 100) / issued : 0;
    }

    /**
     * @dev Get details of a specific debt note
     * @param tokenId ID of debt note
     * @return Record details
     */
    function getDebtNoteDetails(
        uint256 tokenId
    ) external view returns (DebtNoteRecord memory) {
        require(_exists(tokenId), "Debt note does not exist");
        return debtNotes[tokenId];
    }

    /**
     * @dev Check if token exists
     * @param tokenId Token ID to check
     * @return Boolean indicating if token exists
     */
    function _exists(uint256 tokenId) internal view override returns (bool) {
        return debtNotes[tokenId].debtor != address(0);
    }
}
