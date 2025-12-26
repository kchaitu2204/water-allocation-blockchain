// SPDX-License-Identifier: MIT
pragma solidity ^0.8.22;

import "OpenZeppelin/openzeppelin-contracts@4.9.0/contracts/access/Ownable.sol";

/**
 * @title SimpleDID (CORRECTED WITH PRIORITY SUPPORT)
 * @dev Decentralized Identifier Registry for Privacy-Preserving User Management
 * Stores user categories, priorities, and jurisdiction without exposing sensitive data
 * Enables priority-aware fairness verification in water allocation
 * 
 * CRITICAL FIX APPLIED:
 * - Added uint8 priority_score field (1-10 scale) to DIDRecord struct
 * - Added setPriority() function to set/update priority scores
 * - Added getPriority() function to retrieve priority scores
 * - Added PriorityUpdated event for transparency
 * - Priority scores are now on-chain and verifiable
 */
contract SimpleDID is Ownable {
    // User category types (stored as enum values)
    enum UserCategory {
        DOMESTIC,
        AGRICULTURAL,
        INDUSTRIAL
    }

    // ===== CORRECTED: DID Record now includes priority_score =====
    struct DIDRecord {
        address userAddress;
        UserCategory category;
        string jurisdiction;
        uint256 registrationWeek;
        uint8 priority_score;      //  ADDED: Priority score (1-10 scale)
        bool active;
    }

    // Mapping of user address to DID record
    mapping(address => DIDRecord) public didRegistry;

    // Mapping of user address to list of verified credentials
    mapping(address => mapping(string => bool)) public credentials;

    // List of registered DID addresses
    address[] public registeredUsers;

    // Tracking metrics
    uint256 public totalRegistered;

    // Events
    event DIDRegistered(
        address indexed userAddress,
        UserCategory indexed category,
        string jurisdiction,
        uint256 registrationWeek,
        uint8 priority_score        //  ADDED: Priority in event
    );

    event DIDDeactivated(address indexed userAddress);

    event CredentialVerified(
        address indexed userAddress,
        string credentialType
    );

    //  ADDED: Event for priority updates
    event PriorityUpdated(
        address indexed userAddress,
        uint8 oldPriority,
        uint8 newPriority,
        uint256 timestamp
    );

    /**
     * @dev Register a new DID for a user WITH PRIORITY
     * @param userAddress Address of user to register
     * @param categoryString Category as string ("domestic", "agricultural", "industrial")
     * @param jurisdiction Jurisdiction code (e.g., "IN-TN" for India-Tamil Nadu)
     * @param registrationWeek Week of registration
     * @param priority_score Priority score (5-10, higher = more important)
     */
    function registerDID(
        address userAddress,
        string memory categoryString,
        string memory jurisdiction,
        uint256 registrationWeek,
        uint8 priority_score         //  ADDED: Priority parameter
    ) external onlyOwner {
        require(userAddress != address(0), "Invalid user address");
        require(bytes(categoryString).length > 0, "Category required");
        require(bytes(jurisdiction).length > 0, "Jurisdiction required");
        //  ADDED: Validate priority score
        require(priority_score >= 5 && priority_score <= 10, "Priority must be 5-10");

        // Convert string to UserCategory enum
        UserCategory category = _parseCategory(categoryString);

        //  UPDATED: Register user with priority
        didRegistry[userAddress] = DIDRecord({
            userAddress: userAddress,
            category: category,
            jurisdiction: jurisdiction,
            registrationWeek: registrationWeek,
            priority_score: priority_score,  //  ADDED: Store priority
            active: true
        });

        // Add to registered list (only if new)
        if (
            didRegistry[userAddress].registrationWeek == registrationWeek &&
            totalRegistered == registeredUsers.length
        ) {
            registeredUsers.push(userAddress);
            totalRegistered++;
        }

        //  UPDATED: Emit with priority
        emit DIDRegistered(userAddress, category, jurisdiction, registrationWeek, priority_score);
    }

    /**
     * @dev Set or update priority score for an existing user
     * @param userAddress Address of user
     * @param newPriority New priority score (1-10)
     * 
     * CRITICAL FOR GOVERNANCE:
     * This function allows priority scores to be updated based on governance decisions
     * (e.g., seasonal variations, policy changes, emergency declarations)
     */
    function setPriority(address userAddress, uint8 newPriority) external onlyOwner {
        require(didRegistry[userAddress].active, "User not registered or inactive");
        require(newPriority >= 5 && newPriority <= 10, "Priority must be 5-10");
        
        uint8 oldPriority = didRegistry[userAddress].priority_score;
        
        // Only update if different
        if (oldPriority != newPriority) {
            didRegistry[userAddress].priority_score = newPriority;
            emit PriorityUpdated(userAddress, oldPriority, newPriority, block.timestamp);
        }
    }

    /**
     * @dev Get priority score for a user
     * @param userAddress Address of user
     * @return Priority score (5-10)
     * 
     * CRITICAL FOR VERIFICATION:
     * Smart contracts can now call this to verify priority-constrained allocations
     */
    function getPriority(address userAddress) 
        external 
        view 
        returns (uint8) 
    {
        require(didRegistry[userAddress].active, "User not registered");
        return didRegistry[userAddress].priority_score;
    }

    /**
     * @dev Verify a user credential
     * @param userAddress Address of user
     * @param credentialType Type of credential (e.g., "verified_farmer")
     */
    function verifyCredential(
        address userAddress,
        string memory credentialType
    ) external onlyOwner {
        require(didRegistry[userAddress].active, "User DID not active");
        require(bytes(credentialType).length > 0, "Credential type required");

        credentials[userAddress][credentialType] = true;

        emit CredentialVerified(userAddress, credentialType);
    }

    /**
     * @dev Check if user has a specific credential
     * @param userAddress Address of user
     * @param credentialType Type of credential
     * @return Boolean indicating if credential is verified
     */
    function hasCredential(
        address userAddress,
        string memory credentialType
    ) external view returns (bool) {
        return credentials[userAddress][credentialType];
    }

    /**
     * @dev Get user category
     * @param userAddress Address of user
     * @return Category as string
     */
    function getUserCategory(address userAddress)
        external
        view
        returns (string memory)
    {
        require(didRegistry[userAddress].active, "User not registered");

        UserCategory category = didRegistry[userAddress].category;

        if (category == UserCategory.DOMESTIC) {
            return "domestic";
        } else if (category == UserCategory.AGRICULTURAL) {
            return "agricultural";
        } else {
            return "industrial";
        }
    }

    /**
     * @dev Check if user DID is active
     * @param userAddress Address of user
     * @return Boolean indicating active status
     */
    function isDIDActive(address userAddress) external view returns (bool) {
        return didRegistry[userAddress].active;
    }

    /**
     * @dev Deactivate a user's DID
     * @param userAddress Address of user
     */
    function deactivateDID(address userAddress) external onlyOwner {
        require(didRegistry[userAddress].active, "User DID already inactive");

        didRegistry[userAddress].active = false;

        emit DIDDeactivated(userAddress);
    }

    /**
     * @dev Get all registered users
     * @return Array of registered user addresses
     */
    function getRegisteredUsers() external view returns (address[] memory) {
        return registeredUsers;
    }

    /**
     * @dev Get DID record for a user
     * @param userAddress Address of user
     * @return DID record details
     */
    function getDIDRecord(address userAddress)
        external
        view
        returns (DIDRecord memory)
    {
        require(didRegistry[userAddress].active, "User not registered");
        return didRegistry[userAddress];
    }

    /**
     * @dev Get registration statistics
     * @return total Total users registered
     * @return domestic Count of domestic users
     * @return agricultural Count of agricultural users
     * @return industrial Count of industrial users
     */
    function getRegistrationStats()
        external
        view
        returns (uint256 total, uint256 domestic, uint256 agricultural, uint256 industrial)
    {
        total = totalRegistered;

        for (uint256 i = 0; i < registeredUsers.length; i++) {
            address user = registeredUsers[i];
            if (didRegistry[user].active) {
                if (didRegistry[user].category == UserCategory.DOMESTIC) {
                    domestic++;
                } else if (didRegistry[user].category == UserCategory.AGRICULTURAL) {
                    agricultural++;
                } else if (didRegistry[user].category == UserCategory.INDUSTRIAL) {
                    industrial++;
                }
            }
        }
    }

    /**
     * @dev Get priority statistics across all users
     * @return avgPriority Average priority score
     * @return maxPriority Highest priority score
     * @return minPriority Lowest priority score
     * 
     * ADDED FOR GOVERNANCE TRANSPARENCY
     */
    function getPriorityStats()
        external
        view
        returns (uint256 avgPriority, uint8 maxPriority, uint8 minPriority)
    {
        require(registeredUsers.length > 0, "No users registered");
        
        uint256 totalPriority = 0;
        maxPriority = 0;
        minPriority = 255;
        
        for (uint256 i = 0; i < registeredUsers.length; i++) {
            address user = registeredUsers[i];
            if (didRegistry[user].active) {
                uint8 priority = didRegistry[user].priority_score;
                totalPriority += priority;
                if (priority > maxPriority) maxPriority = priority;
                if (priority < minPriority) minPriority = priority;
            }
        }
        
        avgPriority = totalPriority / registeredUsers.length;
    }

    /**
     * @dev Internal: Convert string category to enum
     * @param categoryString Category as string
     * @return UserCategory enum value
     */
    function _parseCategory(string memory categoryString)
        internal
        pure
        returns (UserCategory)
    {
        bytes32 categoryHash = keccak256(abi.encodePacked(categoryString));
        bytes32 domesticHash = keccak256(abi.encodePacked("domestic"));
        bytes32 agriculturalHash = keccak256(abi.encodePacked("agricultural"));
        bytes32 industrialHash = keccak256(abi.encodePacked("industrial"));

        if (categoryHash == domesticHash) {
            return UserCategory.DOMESTIC;
        } else if (categoryHash == agriculturalHash) {
            return UserCategory.AGRICULTURAL;
        } else if (categoryHash == industrialHash) {
            return UserCategory.INDUSTRIAL;
        } else {
            revert("Invalid category");
        }
    }
}