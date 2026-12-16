import { parseAbi } from "viem";

// 不托管资金版 TrustRegistry：只列 MCP 服务器用到的函数、事件和全部自定义错误（用于把回滚翻译成人话）。
// test/abi.test.ts 会核对它们和 Foundry 编译产物一致。
// Only what the server uses, plus every custom error. Checked against the Foundry build by test/abi.test.ts.
const AGENT = "(bool registered, address payTo, uint32 pledgeHours, uint32 reviewCount, uint32 distinctBuyers, uint32 disputesLost, uint32 disputesWon, uint32 breaches, uint64 firstBreachAt, uint256 paidVolume, uint256 attestedVolume, uint256 reviewWeight, uint256 weightedScore, uint256 lostVolume, string metadataURI)";
const RECEIPT = "(address buyer, address agent, address token, uint256 amount, uint256 usdValue, uint64 paidAt, uint32 pledgeHours, uint8 source, bool referred, bool billable, bool reviewed, bool disputed, bytes32 jobRef, address payTo)";
const DISPUTE = "(uint256 receiptId, uint64 openedAt, uint64 votingEndsAt, uint64 revealEndsAt, uint64 seedBlock, uint64 refundDeadline, uint8 status, bool refunded, bool breached, uint16 faultVotes, uint16 clearVotes, uint16 revealedCount, uint32 poolSize, bytes32 seed, string evidenceURI, address[] voters)";
const REFERRAL = "(address buyer, address agent, uint64 issuedAt, uint64 expiresAt, bytes signature)";

export const registryAbi = parseAbi([
  "function params() view returns (uint64 disputeWindow, uint64 votingPeriod, uint64 revealPeriod, uint32 maxPledgeHours, uint16 committeeSize, uint16 minVoters, uint16 maxVoters, uint256 minPaymentUsd)",
  "function feeTerms() view returns (uint16 referralFeeBps, uint32 newClientDays, uint256 monthlyCapUsd, uint64 freeUntil)",
  "function owner() view returns (address)",
  "function referralSigner() view returns (address)",
  "function feeRecipient() view returns (address)",
  "function reviewerCount() view returns (uint32)",
  "function reviewers(address) view returns (bool active, uint64 addedAt, uint32 points, uint32 wrongVotes, uint32 missedVotes)",
  "function allowedToken(address) view returns (bool)",
  "function tokenDecimals(address) view returns (uint8)",
  `function getAgent(address agent) view returns (${AGENT})`,
  `function getReceipt(uint256 id) view returns (${RECEIPT})`,
  `function getDispute(uint256 id) view returns (${DISPUTE})`,
  "function reputationScore(address agent) view returns (uint256)",
  "function reviewScore(uint256) view returns (uint8)",
  "function reviewVoided(uint256) view returns (bool)",
  "function disputeOfReceipt(uint256) view returns (uint256)",
  "function receiptCount() view returns (uint256)",
  "function disputeCount() view returns (uint256)",
  "function voteOf(uint256, address) view returns (uint8)",
  "function isSelected(uint256 disputeId, address voter) view returns (bool)",
  "function voteHash(uint256 disputeId, address voter, bool agentAtFault, bytes32 salt) pure returns (bytes32)",
  "function authNonce(address agent, bytes32 jobRef, address expectedPayTo, uint32 expectedPledgeHours, bytes32 refHash) view returns (bytes32)",
  `function referralHash(${REFERRAL} ref) pure returns (bytes32)`,
  "function jobRefUsed(bytes32) view returns (bool)",
  "function registerAgent(address payTo, string metadataURI)",
  "function updateAgent(address payTo, string metadataURI)",
  "function setPledge(uint32 hours_)",
  `function payDirect(address agent, address token, uint256 amount, bytes32 jobRef, address expectedPayTo, uint32 expectedPledgeHours, ${REFERRAL} ref) returns (uint256 receiptId)`,
  `function payWithAuthorization(address agent, address token, address buyer, uint256 amount, uint256 validAfter, uint256 validBefore, bytes32 jobRef, address expectedPayTo, uint32 expectedPledgeHours, uint8 v, bytes32 r, bytes32 s, ${REFERRAL} ref) returns (uint256 receiptId)`,
  `function recordSellerReceipt(address agent, address token, uint256 amount, bytes32 jobRef, uint64 paidAt, bytes32 paymentTx, bytes sellerSig, ${REFERRAL} ref) returns (uint256 receiptId)`,
  "function review(uint256 receiptId, uint8 score)",
  "function openDispute(uint256 receiptId, string evidenceURI) returns (uint256 disputeId)",
  "function commitVote(uint256 disputeId, bytes32 commitHash)",
  "function revealVote(uint256 disputeId, bool agentAtFault, bytes32 salt)",
  "function resolve(uint256 disputeId)",
  "function refund(uint256 disputeId)",
  "function confirmRefund(uint256 disputeId)",
  "function markBreach(uint256 disputeId)",
  "event AgentRegistered(address indexed agent, address payTo, string metadataURI)",
  "event Paid(uint256 indexed receiptId, address indexed buyer, address indexed agent, address token, uint256 amount, uint256 usdValue, uint8 source, bytes32 jobRef)",
  "event Referred(uint256 indexed receiptId, address indexed buyer, address indexed agent, bool billable)",
  "event DisputeOpened(uint256 indexed disputeId, uint256 indexed receiptId, string evidenceURI)",
  ...[
    "NotOwner", "NotRegistered", "AlreadyRegistered", "PayToTaken", "BadPayTo", "PayToChanged", "PledgeMismatch", "TokenTransferMismatch", "JobRefUsed", "TokenNotAllowed", "BelowMinPayment", "SelfPayment",
    "BadNonce", "BadSignature", "ReceiptAlreadyRecorded", "BadReferral", "NotBuyer", "AlreadyReviewed", "BadScore",
    "UnverifiedReceipt", "ReceiptDisputed", "AlreadyDisputed", "DisputeWindowClosed", "PledgeTooLong", "DisputeNotOpen",
    "VotingClosed", "AlreadyVoted", "TooManyVoters", "ConflictOfInterest", "NotReviewer", "NotSelected", "NotRevealPhase",
    "NotCommitted", "BadReveal", "VotingStillOpen", "NoRefundDue", "RefundDeadlineNotPassed", "ZeroAddress",
    "ECDSAInvalidSignature", "InvalidShortString",
  ].map((e) => `error ${e}()`),
  "error ECDSAInvalidSignatureLength(uint256 length)",
  "error ECDSAInvalidSignatureS(bytes32 s)",
  "error StringTooLong(string str)",
  "error SafeERC20FailedOperation(address token)",
]);

/** 测试币（tUSDC 带 EIP-3009；tUSDT 模仿真 USDT，不返回 bool）。Test tokens. */
export const tokenAbi = parseAbi([
  "function balanceOf(address) view returns (uint256)",
  "function allowance(address owner, address spender) view returns (uint256)",
  "function decimals() view returns (uint8)",
  "function approve(address spender, uint256 value)",
  "function faucet()",
]);
