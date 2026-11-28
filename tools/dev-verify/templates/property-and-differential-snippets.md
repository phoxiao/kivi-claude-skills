# Property & Differential Testing Starter Reference

Use this reference when `.verify/checklist.yml` triggers `property-test-invariants` or `differential-test-migration`.

## 1. Property Tests (Constraints That Cannot Break)

Focus on four universal properties:
- **Round-trip**: `decode(encode(x)) == x`
- **Invariant**: e.g. balance never negative, normalized keys always lowercase, DAG never contains cycles
- **Idempotency**: `f(f(x)) == f(x)` (normalization, migrations, retried writes)
- **Equivalence**: optimized implementation equals simple reference implementation

### Python (`hypothesis`)
```python
from hypothesis import given, strategies as st

@given(st.text())
def test_roundtrip_encoding(raw: str) -> None:
    assert decode(encode(raw)) == raw
```

### TypeScript / JavaScript (`fast-check`)
```ts
import fc from "fast-check";
import { describe, it, expect } from "vitest";

describe("normalizer properties", () => {
  it("is idempotent", () => {
    fc.assert(fc.property(fc.string(), (s) => {
      expect(normalize(normalize(s))).toBe(normalize(s));
    }));
  });
});
```

### Go (`pgregory.net/rapid`)
```go
func TestNormalizeIdempotent(t *testing.T) {
    rapid.Check(t, func(t *rapid.T) {
        s := rapid.String().Draw(t, "s")
        once := Normalize(s)
        if Normalize(once) != once {
            t.Fatalf("not idempotent: %q -> %q", s, once)
        }
    })
}
```

### Rust (`proptest`)
```rust
proptest! {
    #[test]
    fn roundtrip_codec(s in ".*") {
        prop_assert_eq!(decode(&encode(&s)).unwrap(), s);
    }
}
```

## 2. Differential Tests (Old System as Oracle)

When rewriting a parser, engine, or migration:
1. Run the **old** and **new** implementations on the same randomized inputs or anonymized production traffic sample.
2. Normalize irrelevant fields (timestamps, request IDs, insignificant whitespace).
3. Assert equality except for an explicit `APPROVED_DIFFS` list documenting intentional behavioral changes.
