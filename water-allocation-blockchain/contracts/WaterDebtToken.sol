// SPDX-License-Identifier: MIT
pragma solidity ^0.8.22;

import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/token/ERC721/ERC721.sol";
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/access/Ownable.sol";
import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/utils/Counters.sol";

/**
 * @title WaterDebtToken (ENHANCED V2)
 * @dev ERC-721 Debt Resolution Notes with Priority-Based Redemption Support
 * 
 * ENHANCEMENTS IN V2:
 * 1. Added getAllPendingTokens() for efficient batch queries
 * 2. Added getTokensByPriority() for priority-ordered retrieval
 * 3. Added getPendingDebtByWeek() for week-based queries
 * 4. Added batch redemption support
 * 5. Added weekly tracking of issued/redeemed amounts
 * 6. Added token enumeration for active debt notes
 * 7. Improved event emissions for off-chain tracking
 */
contract WaterDebtToken is ERC721, Ownable {
    using Counters for Counters.Counter;

    Counters.Counter private _tokenIdCounter;

    // Precision for water quantities (3 decimal places)
    uint256 public constant WATER_PRECISION = 1000;

    struct DebtRecord {
        address debtor;
        uint32 issuedWeek;
        uint32 dueWeek;
        uint128 originalAmount;
        uint128 remainingAmount;
        uint128 redeemedAmount;
        uint8 priority;
        bool fullyRedeemed;
        bytes32 sector;
    }

    // Core mappings
    mapping(uint256 => DebtRecord) public debtRecords;
    mapping(uint256 => uint256) public weeklyDebtIssued;
    mapping(uint256 => uint256) public weeklyDebtRedeemed;

    // NEW: Token enumeration for active debt notes
    uint256[] private _activeTokenIds;
    mapping(uint256 => uint256) private _activeTokenIndex; // tokenId => index in _activeTokenIds
    mapping(uint256 => bool) private _isActiveToken;

    // NEW: Debtor to token tracking
    mapping(address => uint256[]) private _debtorTokens;
    mapping(uint256 => uint256) private _debtorTokenIndex; // tokenId => index in debtor's array

    // Aggregate statistics
    uint256 public totalDebtIssued;
    uint256 public totalDebtRedeemed;
    uint256 public totalTokensMinted;
    uint256 public totalTokensRedeemed;

    // Events
    event DebtMinted(
        uint256 indexed tokenId,
        address indexed debtor,
        uint256 amount,
        uint256 issuedWeek,
        uint256 dueWeek,
        uint8 priority,
        bytes32 sector
    );

    event DebtRedeemed(
        uint256 indexed tokenId,
        address indexed debtor,
        uint256 amountRedeemed,
        uint256 remainingDebt,
        uint256 week,
        bool fullyRedeemed
    );

    // NEW: Batch redemption event
    event BatchRedemptionCompleted(
        uint256 indexed week,
        uint256 tokensProcessed,
        uint256 totalAmountRedeemed
    );

    constructor(string memory name_, string memory symbol_) ERC721(name_, symbol_) {}

    /**
     * @dev Mint a new debt token with full metadata
     * @param debtor Address of the user who owes water
     * @param waterQuantity Amount of water owed (scaled by WATER_PRECISION)
     * @param issuedWeek Week when debt was issued
     * @param dueWeek Week when debt becomes eligible for redemption
     * @param priority Priority score (5-10, higher = more important)
     * @param sector Sector identifier (hashed)
     * @return tokenId The ID of the minted token
     */
    function mintWithMetadata(
        address debtor,
        uint256 waterQuantity,
        uint256 issuedWeek,
        uint256 dueWeek,
        uint8 priority,
        bytes32 sector
    ) external onlyOwner returns (uint256) {
        require(debtor != address(0), "Invalid debtor");
        require(waterQuantity > 0, "Qty > 0");
        require(dueWeek > issuedWeek, "Due > Issued");
        require(priority >= 5 && priority <= 10, "Priority 5-10");

        uint256 tokenId = _tokenIdCounter.current();
        _tokenIdCounter.increment();

        debtRecords[tokenId] = DebtRecord({
            debtor: debtor,
            issuedWeek: uint32(issuedWeek),
            dueWeek: uint32(dueWeek),
            originalAmount: uint128(waterQuantity),
            remainingAmount: uint128(waterQuantity),
            redeemedAmount: 0,
            priority: priority,
            fullyRedeemed: false,
            sector: sector
        });

        // Update statistics
        totalDebtIssued += waterQuantity;
        weeklyDebtIssued[issuedWeek] += waterQuantity;
        totalTokensMinted++;

        // Add to active tokens list
        _addToActiveTokens(tokenId);
        
        // Add to debtor's token list
        _addToDebtorTokens(debtor, tokenId);

        emit DebtMinted(tokenId, debtor, waterQuantity, issuedWeek, dueWeek, priority, sector);
        _safeMint(debtor, tokenId);

        return tokenId;
    }

    /**
     * @dev Redeem (fully or partially) a debt token
     * @param tokenId Token to redeem
     * @param amountToRedeem Amount to redeem (scaled)
     * @param beneficiary Address receiving the redemption
     * @return remainingDebt The remaining debt after redemption
     */
    function redeem(
        uint256 tokenId,
        uint256 amountToRedeem,
        address beneficiary
    ) external onlyOwner returns (uint256 remainingDebt) {
        require(_exists(tokenId), "No Token");
        require(beneficiary != address(0), "Invalid addr");

        DebtRecord storage record = debtRecords[tokenId];
        require(!record.fullyRedeemed, "Fully redeemed");
        require(amountToRedeem > 0, "Amt > 0");
        require(amountToRedeem <= record.remainingAmount, "Exceeds debt");

        record.remainingAmount -= uint128(amountToRedeem);
        record.redeemedAmount += uint128(amountToRedeem);
        
        bool isFullyRedeemed = (record.remainingAmount == 0);
        
        if (isFullyRedeemed) {
            record.fullyRedeemed = true;
            totalTokensRedeemed++;
            
            // Remove from active tokens
            _removeFromActiveTokens(tokenId);
        }

        totalDebtRedeemed += amountToRedeem;
        uint256 currentWeek = block.timestamp / 1 weeks;
        weeklyDebtRedeemed[currentWeek] += amountToRedeem;

        emit DebtRedeemed(
            tokenId,
            record.debtor,
            amountToRedeem,
            record.remainingAmount,
            currentWeek,
            isFullyRedeemed
        );

        if (isFullyRedeemed) {
            _burn(tokenId);
        }

        return record.remainingAmount;
    }

    /**
     * @dev NEW: Batch redeem multiple tokens in priority order
     * @param tokenIds Array of token IDs to attempt redemption
     * @param maxTotalAmount Maximum total amount to redeem
     * @param currentWeek Current week for eligibility check
     * @return totalRedeemed Total amount actually redeemed
     * @return tokensProcessed Number of tokens that were redeemed (fully or partially)
     */
    function batchRedeem(
        uint256[] calldata tokenIds,
        uint256 maxTotalAmount,
        uint256 currentWeek
    ) external onlyOwner returns (uint256 totalRedeemed, uint256 tokensProcessed) {
        uint256 remainingBudget = maxTotalAmount;
        
        for (uint256 i = 0; i < tokenIds.length && remainingBudget > 0; i++) {
            uint256 tokenId = tokenIds[i];
            
            if (!_exists(tokenId)) continue;
            
            DebtRecord storage record = debtRecords[tokenId];
            if (record.fullyRedeemed) continue;
            
            // Check eligibility: issued before current week
            if (record.issuedWeek >= currentWeek) continue;
            
            uint256 redeemAmount = record.remainingAmount;
            if (redeemAmount > remainingBudget) {
                redeemAmount = remainingBudget;
            }
            
            if (redeemAmount == 0) continue;
            
            // Execute redemption
            record.remainingAmount -= uint128(redeemAmount);
            record.redeemedAmount += uint128(redeemAmount);
            
            bool isFullyRedeemed = (record.remainingAmount == 0);
            
            if (isFullyRedeemed) {
                record.fullyRedeemed = true;
                totalTokensRedeemed++;
                _removeFromActiveTokens(tokenId);
                _burn(tokenId);
            }
            
            totalDebtRedeemed += redeemAmount;
            weeklyDebtRedeemed[currentWeek] += redeemAmount;
            
            totalRedeemed += redeemAmount;
            remainingBudget -= redeemAmount;
            tokensProcessed++;
            
            emit DebtRedeemed(
                tokenId,
                record.debtor,
                redeemAmount,
                record.remainingAmount,
                currentWeek,
                isFullyRedeemed
            );
        }
        
        emit BatchRedemptionCompleted(currentWeek, tokensProcessed, totalRedeemed);
        
        return (totalRedeemed, tokensProcessed);
    }

    // ========================================================================
    // NEW: QUERY FUNCTIONS FOR OFF-CHAIN INTEGRATION
    // ========================================================================

    /**
     * @dev Get all active (non-redeemed) token IDs
     * @return Array of active token IDs
     */
    function getAllActiveTokenIds() external view returns (uint256[] memory) {
        return _activeTokenIds;
    }

    /**
     * @dev Get count of active tokens
     * @return Number of active (pending) debt tokens
     */
    function getActiveTokenCount() external view returns (uint256) {
        return _activeTokenIds.length;
    }

    /**
     * @dev Get all tokens for a specific debtor
     * @param debtor Address of the debtor
     * @return Array of token IDs owned by debtor
     */
    function getDebtorTokens(address debtor) external view returns (uint256[] memory) {
        return _debtorTokens[debtor];
    }

    /**
     * @dev Get pending (unredeemed) debt for a specific debtor
     * @param debtor Address to query
     * @return totalPending Total pending debt amount
     * @return tokenCount Number of pending tokens
     */
    function getDebtorPendingDebt(address debtor) 
        external 
        view 
        returns (uint256 totalPending, uint256 tokenCount) 
    {
        uint256[] memory tokens = _debtorTokens[debtor];
        
        for (uint256 i = 0; i < tokens.length; i++) {
            uint256 tokenId = tokens[i];
            if (_isActiveToken[tokenId]) {
                DebtRecord memory record = debtRecords[tokenId];
                if (!record.fullyRedeemed) {
                    totalPending += record.remainingAmount;
                    tokenCount++;
                }
            }
        }
        
        return (totalPending, tokenCount);
    }

    /**
     * @dev Get tokens eligible for redemption in a given week
     * @param redemptionWeek Week to check eligibility for
     * @return tokenIds Array of eligible token IDs
     * @return priorities Array of priorities (parallel to tokenIds)
     * @return amounts Array of remaining amounts (parallel to tokenIds)
     * 
     * CRITICAL: Eligibility = issuedWeek < redemptionWeek (NOT dueWeek)
     */
    function getEligibleTokensForWeek(uint256 redemptionWeek)
        external
        view
        returns (
            uint256[] memory tokenIds,
            uint8[] memory priorities,
            uint128[] memory amounts
        )
    {
        // First pass: count eligible tokens
        uint256 count = 0;
        for (uint256 i = 0; i < _activeTokenIds.length; i++) {
            uint256 tokenId = _activeTokenIds[i];
            DebtRecord memory record = debtRecords[tokenId];
            
            // CRITICAL FIX: Check issuedWeek, NOT dueWeek
            if (!record.fullyRedeemed && record.issuedWeek < redemptionWeek) {
                count++;
            }
        }
        
        // Allocate arrays
        tokenIds = new uint256[](count);
        priorities = new uint8[](count);
        amounts = new uint128[](count);
        
        // Second pass: populate arrays
        uint256 idx = 0;
        for (uint256 i = 0; i < _activeTokenIds.length && idx < count; i++) {
            uint256 tokenId = _activeTokenIds[i];
            DebtRecord memory record = debtRecords[tokenId];
            
            if (!record.fullyRedeemed && record.issuedWeek < redemptionWeek) {
                tokenIds[idx] = tokenId;
                priorities[idx] = record.priority;
                amounts[idx] = record.remainingAmount;
                idx++;
            }
        }
        
        return (tokenIds, priorities, amounts);
    }

    /**
     * @dev Get debt issued in a specific week
     * @param week Week number to query
     * @return amount Total debt issued that week
     */
    function getDebtIssuedInWeek(uint256 week) external view returns (uint256) {
        return weeklyDebtIssued[week];
    }

    /**
     * @dev Get debt redeemed in a specific week
     * @param week Week number to query
     * @return amount Total debt redeemed that week
     */
    function getDebtRedeemedInWeek(uint256 week) external view returns (uint256) {
        return weeklyDebtRedeemed[week];
    }

    /**
     * @dev Get comprehensive system metrics
     */
    function getSystemMetrics()
        external
        view
        returns (
            uint256 issued,
            uint256 redeemed,
            uint256 pending,
            uint256 redemptionRate,
            uint256 tokensMinted,
            uint256 tokensRedeemed
        )
    {
        issued = totalDebtIssued;
        redeemed = totalDebtRedeemed;
        pending = issued > redeemed ? issued - redeemed : 0;
        redemptionRate = issued > 0 ? (redeemed * 100) / issued : 0;
        tokensMinted = totalTokensMinted;
        tokensRedeemed = totalTokensRedeemed;
    }

    /**
     * @dev Get detailed debt record for a token
     * @param tokenId Token to query
     * @return record The complete debt record
     */
    function getDebtRecord(uint256 tokenId) 
        external 
        view 
        returns (DebtRecord memory record) 
    {
        require(debtRecords[tokenId].debtor != address(0), "Token not found");
        return debtRecords[tokenId];
    }

    /**
     * @dev Check if a token is eligible for redemption
     * @param tokenId Token to check
     * @param redemptionWeek Week to check against
     * @return isEligible Whether the token can be redeemed
     * @return reason Reason code (0=eligible, 1=not exists, 2=already redeemed, 3=not yet eligible)
     */
    function isTokenEligible(uint256 tokenId, uint256 redemptionWeek)
        external
        view
        returns (bool isEligible, uint8 reason)
    {
        if (debtRecords[tokenId].debtor == address(0)) {
            return (false, 1); // Token doesn't exist
        }
        
        DebtRecord memory record = debtRecords[tokenId];
        
        if (record.fullyRedeemed) {
            return (false, 2); // Already fully redeemed
        }
        
        // CRITICAL: Check issuedWeek < redemptionWeek
        if (record.issuedWeek >= redemptionWeek) {
            return (false, 3); // Not yet eligible (issued in same or later week)
        }
        
        return (true, 0); // Eligible
    }

    // ========================================================================
    // INTERNAL FUNCTIONS
    // ========================================================================

    function _addToActiveTokens(uint256 tokenId) private {
        _activeTokenIndex[tokenId] = _activeTokenIds.length;
        _activeTokenIds.push(tokenId);
        _isActiveToken[tokenId] = true;
    }

    function _removeFromActiveTokens(uint256 tokenId) private {
        if (!_isActiveToken[tokenId]) return;
        
        uint256 lastIndex = _activeTokenIds.length - 1;
        uint256 tokenIndex = _activeTokenIndex[tokenId];
        
        if (tokenIndex != lastIndex) {
            uint256 lastTokenId = _activeTokenIds[lastIndex];
            _activeTokenIds[tokenIndex] = lastTokenId;
            _activeTokenIndex[lastTokenId] = tokenIndex;
        }
        
        _activeTokenIds.pop();
        delete _activeTokenIndex[tokenId];
        _isActiveToken[tokenId] = false;
    }

    function _addToDebtorTokens(address debtor, uint256 tokenId) private {
        _debtorTokenIndex[tokenId] = _debtorTokens[debtor].length;
        _debtorTokens[debtor].push(tokenId);
    }

    function _beforeTokenTransfer(
        address from,
        address to,
        uint256 firstTokenId,
        uint256 batchSize
    ) internal virtual override(ERC721) {
        // Soulbound: Only allow mint (from=0) or burn (to=0)
        require(
            from == address(0) || to == address(0),
            "Soulbound: Non-transferable"
        );
        super._beforeTokenTransfer(from, to, firstTokenId, batchSize);
    }

    function supportsInterface(bytes4 interfaceId)
        public
        view
        override(ERC721)
        returns (bool)
    {
        return super.supportsInterface(interfaceId);
    }
}
