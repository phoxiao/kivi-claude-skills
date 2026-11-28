# Three-tier project verification governance

Status: accepted

The local workspace spans 60+ repositories ranging from throwaway scripts to multi-container production systems, so applying a uniform heavyweight verification stack would stall lightweight work while lowering the bar globally would leave critical systems under-verified. We classify repositories into three Verification Tiers (Tier 1 Core, Tier 2 Standard, Tier 3 Lightweight) declared at the repository root, with undeclared repositories defaulting to Tier 3 so adoption is incremental and opt-in upward.

## Consequences

- Existing repositories keep working without sudden commit friction until explicitly promoted to Tier 1 or Tier 2.
- New repositories generated via `scaffold` can default directly to Tier 2 (or Tier 1 on request) from day one.
