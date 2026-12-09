"""WeFlow-Harness v6.2.0 — Open-Source Super-Agent Harness for Client Coordination <-> Control Plane MCP."""
from __future__ import annotations

import importlib
from typing import Any

__version__ = "6.3.0"

_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    # .models
    "AgentProfile": (".models", "AgentProfile"),
    "EvalMode": (".models", "EvalMode"),
    "GateVerdict": (".models", "GateVerdict"),
    "InlineSpillCard": (".models", "InlineSpillCard"),
    "Mandate": (".models", "Mandate"),
    "MediaAsset": (".models", "MediaAsset"),
    "MediaTask": (".models", "MediaTask"),
    "MediaTaskState": (".models", "MediaTaskState"),
    "MemoryDomain": (".models", "MemoryDomain"),
    "PolicySnapshot": (".models", "PolicySnapshot"),
    "Thread": (".models", "Thread"),
    "Ticket": (".models", "Ticket"),
    "TicketState": (".models", "TicketState"),
    "Trigger": (".models", "Trigger"),
    # .rag
    "ALLOWED_DOMAINS_BY_ROLE": (".rag", "ALLOWED_DOMAINS_BY_ROLE"),
    "HybridRAGStore": (".rag", "HybridRAGStore"),
    "ProvenanceLockError": (".rag", "ProvenanceLockError"),
    "validate_hard_guardrails": (".rag", "validate_hard_guardrails"),
    "verify_numeric_faithfulness": (".rag", "verify_numeric_faithfulness"),
    # .multimodal
    "ComfyUIPoolClient": (".multimodal", "ComfyUIPoolClient"),
    "DualQwenVisionClient": (".multimodal", "DualQwenVisionClient"),
    "MultimodalStudio": (".multimodal", "MultimodalStudio"),
    "RealPhotoAnchorViolation": (".multimodal", "RealPhotoAnchorViolation"),
    "STANDARD_WECHAT_EMOJI_MAP": (".multimodal", "STANDARD_WECHAT_EMOJI_MAP"),
    "StickerToImagePipeline": (".multimodal", "StickerToImagePipeline"),
    "VisionVLMClient": (".multimodal", "VisionVLMClient"),
    "build_editorial_card_html": (".multimodal", "build_editorial_card_html"),
    "build_wenyan_wechat_html": (".multimodal", "build_wenyan_wechat_html"),
    "translate_text_emojis": (".multimodal", "translate_text_emojis"),
    # .distribution
    "InstagramGraphConnector": (".distribution", "InstagramGraphConnector"),
    "LinkedInPostsConnector": (".distribution", "LinkedInPostsConnector"),
    "PinterestConnector": (".distribution", "PinterestConnector"),
    "PublicationGateError": (".distribution", "PublicationGateError"),
    "SocialDistributionHub": (".distribution", "SocialDistributionHub"),
    "WeChatOAConnector": (".distribution", "WeChatOAConnector"),
    "XiaohongshuConnector": (".distribution", "XiaohongshuConnector"),
    # .git_pool
    "ConcurrentGitCoordinator": (".git_pool", "ConcurrentGitCoordinator"),
    "check_cross_file_python_ast": (".git_pool", "check_cross_file_python_ast"),
    # .egm
    "EGMGateError": (".egm", "EGMGateError"),
    "build_cold_review_packet": (".egm", "build_cold_review_packet"),
    "cold_review_input_paths": (".egm", "cold_review_input_paths"),
    "freeze_manifest": (".egm", "freeze_manifest"),
    "issue_completion_receipt": (".egm", "issue_completion_receipt"),
    "issue_readiness_receipt": (".egm", "issue_readiness_receipt"),
    "validate_completion": (".egm", "validate_completion"),
    "validate_readiness": (".egm", "validate_readiness"),
    "verify_receipt": (".egm", "verify_receipt"),
    # .wechat
    "ActionRisk": (".wechat", "ActionRisk"),
    "CapabilitySpec": (".wechat", "CapabilitySpec"),
    "ChatWindowInfo": (".wechat", "ChatWindowInfo"),
    "ClientProfile": (".wechat", "ClientProfile"),
    "ContactDirectory": (".wechat", "ContactDirectory"),
    "FORBIDDEN_FINANCIAL_ACTIONS": (".wechat", "FORBIDDEN_FINANCIAL_ACTIONS"),
    "GatewayMode": (".wechat", "GatewayMode"),
    "MockWeChatBackend": (".wechat", "MockWeChatBackend"),
    "PopoutWindowManager": (".wechat", "PopoutWindowManager"),
    "ProactiveEventBus": (".wechat", "ProactiveEventBus"),
    "SafetyPolicy": (".wechat", "SafetyPolicy"),
    "SenderIdentityResolver": (".wechat", "SenderIdentityResolver"),
    "WECHAT_CAPABILITY_MATRIX": (".wechat", "WECHAT_CAPABILITY_MATRIX"),
    "WeChatBackend": (".wechat", "WeChatBackend"),
    "WeChatCapabilityUnsupportedError": (".wechat", "WeChatCapabilityUnsupportedError"),
    "WeChatContact": (".wechat", "WeChatContact"),
    "WeChatError": (".wechat", "WeChatError"),
    "WeChatEventStore": (".wechat", "WeChatEventStore"),
    "WeChatGatewayServer": (".wechat", "WeChatGatewayServer"),
    "WeChatGeneration": (".wechat", "WeChatGeneration"),
    "WeChatMessage": (".wechat", "WeChatMessage"),
    "WeChatMomentPost": (".wechat", "WeChatMomentPost"),
    "WeChatPolicyViolation": (".wechat", "WeChatPolicyViolation"),
    "WeChatSafetyShield": (".wechat", "WeChatSafetyShield"),
    "WeChatSuperDriver": (".wechat", "WeChatSuperDriver"),
    "WeChatWindowUnavailableError": (".wechat", "WeChatWindowUnavailableError"),
    "WeComExternalGroupAdapter": (".wechat", "WeComExternalGroupAdapter"),
    "Win32UIATransportAdapter": (".wechat", "Win32UIATransportAdapter"),
    "Win32WeChatBackend": (".wechat", "Win32WeChatBackend"),
    "FORBIDDEN_PROTOCOLS": (".wechat", "FORBIDDEN_PROTOCOLS"),
    "InboundEnvelope": (".wechat", "InboundEnvelope"),
    "TransportAdapter": (".wechat", "TransportAdapter"),
    "validate_transport_policy": (".wechat", "validate_transport_policy"),
    "fingerprint_item": (".wechat", "fingerprint_item"),
    "list_capabilities": (".wechat", "list_capabilities"),
    "parse_member_count": (".wechat", "parse_member_count"),
    "tail_anchor": (".wechat", "tail_anchor"),
    # .harness_proxy & .mcp_server
    "HARNESS_PROFILES": (".harness_proxy", "HARNESS_PROFILES"),
    "HarnessedAgentProxy": (".harness_proxy", "HarnessedAgentProxy"),
    "WeFlowMCPServer": (".mcp_server", "WeFlowMCPServer"),
    # .context_compiler
    "CompiledContext": (".context_compiler", "CompiledContext"),
    "DEFAULT_SKILL_CARDS": (".context_compiler", "DEFAULT_SKILL_CARDS"),
    "DynamicContextCompiler": (".context_compiler", "DynamicContextCompiler"),
    "OffloadedArtifact": (".context_compiler", "OffloadedArtifact"),
    "ProgressiveSkillRegistry": (".context_compiler", "ProgressiveSkillRegistry"),
    "ScratchpadOffloader": (".context_compiler", "ScratchpadOffloader"),
    "SkillCard": (".context_compiler", "SkillCard"),
    "SkillDiscoveryResult": (".context_compiler", "SkillDiscoveryResult"),
    "GroupMemoryPolicy": (".context_compiler", "GroupMemoryPolicy"),
    "VALID_MEMORY_MODES": (".context_compiler", "VALID_MEMORY_MODES"),
    "compact_history_segments": (".context_compiler", "compact_history_segments"),
    "resolve_group_session_key": (".context_compiler", "resolve_group_session_key"),
    "estimate_tokens": (".context_compiler", "estimate_tokens"),
    # .agentops
    "EvalReport": (".agentops", "EvalReport"),
    "EvolutionGateDecision": (".agentops", "EvolutionGateDecision"),
    "GoldenCase": (".agentops", "GoldenCase"),
    "GoldenEvalFlywheel": (".agentops", "GoldenEvalFlywheel"),
    "TrajectoryStore": (".agentops", "TrajectoryStore"),
    "redact_sensitive": (".agentops", "redact_sensitive"),
    # .c_end_studio
    "C_END_SKU_CATALOG": (".c_end_studio", "C_END_SKU_CATALOG"),
    "CEndSeriesVideoOrchestrator": (".c_end_studio", "CEndSeriesVideoOrchestrator"),
    "SkuCategorySpec": (".c_end_studio", "SkuCategorySpec"),
    "plan_sku_drop": (".c_end_studio", "plan_sku_drop"),
    # .forge_bridge
    "AGENT_CONTINUE_PROFILES": (".forge_bridge", "AGENT_CONTINUE_PROFILES"),
    "AgentContinueFederationBridge": (".forge_bridge", "AgentContinueFederationBridge"),
    "AgentFederationClient": (".forge_bridge", "AgentFederationClient"),
    "BridgeCompatibilityProfile": (".forge_bridge", "BridgeCompatibilityProfile"),
    "ForgeZeroSecretGitHubProxy": (".forge_bridge", "ForgeZeroSecretGitHubProxy"),
    "LocalFederationHub": (".forge_bridge", "LocalFederationHub"),
    "LocalRSIEngine": (".forge_bridge", "LocalRSIEngine"),
    "OwnerIntentBriefClient": (".forge_bridge", "OwnerIntentBriefClient"),
    "ReplyDedupeGuard": (".forge_bridge", "ReplyDedupeGuard"),
    "probe_agent_continue_readyz": (".forge_bridge", "probe_agent_continue_readyz"),
    # .edge_heartbeat & .edge_offload (v5.13.0 thin edge)
    "ThinEdgeOffloadRouter": (".edge_offload", "ThinEdgeOffloadRouter"),
    "apply_windows_low_power_mode": (".edge_heartbeat", "apply_windows_low_power_mode"),
    "collect_windows_edge_telemetry": (".edge_heartbeat", "collect_windows_edge_telemetry"),
    "trim_process_working_set": (".edge_heartbeat", "trim_process_working_set"),
    # .rsi
    "ClosedLoopRSIReconciler": (".rsi", "ClosedLoopRSIReconciler"),
    "GrassRSIDiagnostician": (".rsi", "GrassRSIDiagnostician"),
    # .commerce
    "BUSINESS_UNITS": (".commerce", "BUSINESS_UNITS"),
    "CreativeAttributionLedger": (".commerce", "CreativeAttributionLedger"),
    "FORBIDDEN_DEMO_MARKERS": (".commerce", "FORBIDDEN_DEMO_MARKERS"),
    "NINE_AGENT_COMMERCE_MATRIX": (".commerce", "NINE_AGENT_COMMERCE_MATRIX"),
    "SEASONAL_FRESH_CALENDAR": (".commerce", "SEASONAL_FRESH_CALENDAR"),
    "UnitEconomicsCalculator": (".commerce", "UnitEconomicsCalculator"),
    # .ecosystem
    "AGENT_CONTINUE_V45_RELAY_SPEC": (".ecosystem", "AGENT_CONTINUE_V45_RELAY_SPEC"),
    "AGENT_CONTINUE_V46_RELAY_SPEC": (".ecosystem", "AGENT_CONTINUE_V46_RELAY_SPEC"),
    "B2BCrmPulseBuilder": (".ecosystem", "B2BCrmPulseBuilder"),
    "CredentialHygieneAuditor": (".ecosystem", "CredentialHygieneAuditor"),
    "DotAutoAllowSafetyPolicy": (".ecosystem", "DotAutoAllowSafetyPolicy"),
    "OrgExecutiveBriefBuilder": (".ecosystem", "OrgExecutiveBriefBuilder"),
    "ResearchEnterpriseObservatory": (".ecosystem", "ResearchEnterpriseObservatory"),
    "ResearchWorktreeAuditor": (".ecosystem", "ResearchWorktreeAuditor"),
    "SystemdHealthSentinel": (".ecosystem", "SystemdHealthSentinel"),
    "WeChatGatewayHealthDiagnostic": (".ecosystem", "WeChatGatewayHealthDiagnostic"),
    # .aigc_bridge
    "NODE15_DEFAULT_SPEC": (".aigc_bridge", "NODE15_DEFAULT_SPEC"),
    "Node15WorkerClient": (".aigc_bridge", "Node15WorkerClient"),
    "Storefront4KPreflightGate": (".aigc_bridge", "Storefront4KPreflightGate"),
    "VoiceMusicVideoCatalog": (".aigc_bridge", "VoiceMusicVideoCatalog"),
    "WallMockIssue17ManifestBuilder": (".aigc_bridge", "WallMockIssue17ManifestBuilder"),
    # .super_harness
    "AlibabaThreeGateEvaluator": (".super_harness", "AlibabaThreeGateEvaluator"),
    "DeliverableItem": (".super_harness", "DeliverableItem"),
    "LoopForgeWatermarkBrake": (".super_harness", "LoopForgeWatermarkBrake"),
    "OpportunityCandidate": (".super_harness", "OpportunityCandidate"),
    "ToonflowDeliverableLedger": (".super_harness", "ToonflowDeliverableLedger"),
    "UnifiedSuperHarness": (".super_harness", "UnifiedSuperHarness"),
    "format_mention_prefix": (".super_harness", "format_mention_prefix"),
    "parse_forwarded_chat_history": (".super_harness", "parse_forwarded_chat_history"),
    # .power_context (v6.0.0 federated memory & atomic handoffs)
    "DEFAULT_SCOPES": (".power_context", "DEFAULT_SCOPES"),
    "HandoffClaimConflictError": (".power_context", "HandoffClaimConflictError"),
    "PowerContextEngine": (".power_context", "PowerContextEngine"),
    "PowerContextError": (".power_context", "PowerContextError"),
    "RecallResult": (".power_context", "RecallResult"),
    "ScopeIsolationError": (".power_context", "ScopeIsolationError"),
    "estimate_context_tokens": (".power_context", "estimate_context_tokens"),
    "tokenize_hybrid_terms": (".power_context", "tokenize_hybrid_terms"),
    # .forge_bridge & .orchestration (v6.2.0 readOnlyHint MCP, pruner & agent report dispatcher)
    "MCPToolAnnotations": (".forge_bridge", "MCPToolAnnotations"),
    "MCPReadOnlyAnnotationRegistry": (".forge_bridge", "MCPReadOnlyAnnotationRegistry"),
    "RoleToolPruner": (".orchestration", "RoleToolPruner"),
    "DomainToolPruner": (".orchestration", "DomainToolPruner"),
    "AgentReportDispatcher": (".orchestration", "AgentReportDispatcher"),
    "compute_relative_run_at": (".orchestration", "compute_relative_run_at"),
    "is_verbatim_echo": (".orchestration", "is_verbatim_echo"),
    "classify_crm_telemetry": (".orchestration", "classify_crm_telemetry"),
    # .memory & .distribution (v6.3.0 MiniMax-Code lossless ledger + Growth Engine)
    "DEFAULT_GROWTH_PLATFORMS": (".distribution", "DEFAULT_GROWTH_PLATFORMS"),
    "GrowthDistributionRegistry": (".distribution", "GrowthDistributionRegistry"),
    "LosslessContextLedger": (".memory", "LosslessContextLedger"),
    "PlatformCapabilityRecord": (".distribution", "PlatformCapabilityRecord"),
    "READINESS_STATES": (".distribution", "READINESS_STATES"),
    "is_private_scope": (".memory", "is_private_scope"),
}

__all__ = ["__version__", *sorted(_LAZY_EXPORTS)]


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr_name = target
    module = importlib.import_module(mod_name, __name__)
    value = getattr(module, attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
