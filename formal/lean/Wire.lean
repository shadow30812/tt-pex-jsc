-- Lemmas for the decoded wire schedule. These do not assume that the
-- checker correctly parses every arbitrary binary.
theorem wire_retry (cmd : BitVec 16) (fresh : cmd >>> 15 = 0) :
    ((cmd + 0x8000) &&& 0x7fff) = cmd ∧ ((cmd + 0x8000) >>> 15) = 1 := by
  bv_decide

theorem wire_check (payload other mask : BitVec 16) :
    (other ^^^ payload = mask) ↔ (other = payload ^^^ mask) := by
  bv_decide

-- Given the decoded preCost, common cost (through JMP FLAG), and longest
-- remaining suffix, adding a maximum of one busy detour covers both paths.
theorem wire_deadline (preCost common suffix actual wait limit claim : Nat)
    (shorter : actual ≤ suffix) (ready : wait ≤ common)
    (covered : preCost + common + 8 + common + suffix ≤ claim)
    (accepted : claim < limit) :
    preCost + wait + actual < limit ∧
    preCost + wait + 8 + common + actual < limit := by
  omega

#print axioms wire_retry
#print axioms wire_check
#print axioms wire_deadline
