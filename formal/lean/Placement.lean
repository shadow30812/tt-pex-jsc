-- With a legal FIFO and both chain endpoints requesting service, at least
-- one retires. Read/write use the old occupancy at both boundaries.
theorem handoff (wp rp : BitVec 3) (v a b c d : BitVec 16)
    (u : BitVec 256) (valid : wp - rp ≤ 4) :
    let next := rtl_fifo 0 0 1 v 0 0 1 wp rp a b c d u
    let w := next.extractLsb' 21 3
    let r := next.extractLsb' 24 3
    (w ≠ wp ∨ r ≠ rp) ∧
    (w = wp ↔ wp - rp = 4) ∧ (r = rp ↔ wp = rp) := by
  rw [fifo_matches _ _ _ _ _ _ _ _ _ _ _ _ _ _ valid]
  unfold fifo
  bv_decide

-- If an empty queue delays a simultaneous read, the retry observes the
-- word just pushed, including across the pointer wrap.
theorem retry_data (p : BitVec 3) (v a b c d : BitVec 16) (u : BitVec 256) :
    let n := rtl_fifo 0 0 1 v 0 0 1 p p a b c d u
    let m := rtl_fifo 0 0 0 0 0 0 1 (n.extractLsb' 21 3) (n.extractLsb' 24 3)
      (n.extractLsb' 27 16) (n.extractLsb' 43 16)
      (n.extractLsb' 59 16) (n.extractLsb' 75 16) u
    m.extractLsb' 5 16 = v ∧ m.extractLsb' 21 3 = m.extractLsb' 24 3 := by
  rw [fifo_matches _ _ _ _ _ _ _ _ _ _ _ _ _ _ (show p - p ≤ 4 by bv_decide)]
  dsimp only
  rw [fifo_matches]
  · unfold fifo
    bv_decide
  · unfold fifo
    bv_decide

-- For the generated finite stream, decrementing X while sending its
-- complement produces consecutive 16-bit words.
theorem stream_step (x : BitVec 16) : ~~~(x-1) = (~~~x)+1 := by
  bv_decide

#print axioms handoff
#print axioms retry_data
#print axioms stream_step
