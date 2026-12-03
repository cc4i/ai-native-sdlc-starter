# Good and Bad Tests

## Good Tests (Behavioral, Public Seam)

- Assert observable outputs and state transitions via the public interface.
- Survive internal refactors without editing test code.
- Use independent literal expectations derived from the specification.

```python
# GOOD: verifies observable behavior through the public interface
def test_calculate_total_sums_line_items():
    assert calculate_total([{"price": 10}, {"price": 5}]) == 15
```

## Bad Tests (Implementation-Coupled or Tautological)

- Mocking internal helpers and asserting call counts or call order.
- Bypassing the public API to query raw internal storage instead of reading back through the interface.
- Recomputing expected values with the same formula as the implementation:

```python
# BAD: tautological assertion passes by construction
def test_calculate_total_tautological():
    items = [{"price": 10}, {"price": 5}]
    expected = sum(item["price"] for item in items)
    assert calculate_total(items) == expected
```
