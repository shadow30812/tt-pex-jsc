-- Appended to the extracted netlists by check.sh. Bit zero is the first field.
def divider (rst en restart : BitVec 1) (d : BitVec 16) (f : BitVec 8)
    (cnt : BitVec 16) (acc : BitVec 8) : BitVec 25 :=
  let total := acc.zeroExtend 9 + f.zeroExtend 9
  let period := if d == 0 then 1 else d
  let tick := en &&& BitVec.ofBool (cnt == 0)
  let clear := rst ||| restart
  let nextCnt := if clear == 1 then 0 else if en == 0 then cnt else
    if cnt == 0 then period - 1 + (total >>> 8).zeroExtend 16 else cnt - 1
  let nextAcc := if clear == 1 then 0 else if tick == 1 then total.truncate 8 else acc
  nextAcc ++ nextCnt ++ tick

theorem divider_matches (rst en restart : BitVec 1) (d : BitVec 16) (f : BitVec 8)
    (cnt : BitVec 16) (acc : BitVec 8) (u : BitVec 256) :
    rtl_clkdiv rst en restart d f cnt acc u = divider rst en restart d f cnt acc := by
  unfold rtl_clkdiv divider
  bv_decide

-- Use 17 bits for the elapsed interval. A divider of 65535 can take 65536 ticks.
theorem exact_interval (d : BitVec 16) (f acc : BitVec 8) (u : BitVec 256) :
    let next := rtl_clkdiv 0 1 0 d f 0 acc u
    (next.extractLsb' 1 16).zeroExtend 17 + 1 =
      (if d == 0 then 1 else d.zeroExtend 17) +
      (if acc + f < acc then 1 else 0) := by
  rw [divider_matches]
  unfold divider
  bv_decide

def fifo (rst flush push : BitVec 1) (din : BitVec 16) (push2 : BitVec 1)
    (din2 : BitVec 16) (pop : BitVec 1) (wp rp : BitVec 3)
    (m0 m1 m2 m3 : BitVec 16) : BitVec 91 :=
  let level := wp - rp
  let full := level == 4
  let empty := level == 0
  let take := pop == 1 && !empty
  let chain := push == 1 && !full
  let host := push2 == 1 && (level - (if take then 1 else 0) +
    (if chain then 1 else 0) < 4)
  let second := wp + (if chain then 1 else 0)
  let write := fun (slot : BitVec 2) (old : BitVec 16) =>
    if host && second.truncate 2 == slot then din2
    else if chain && wp.truncate 2 == slot then din else old
  let clear := (rst ||| flush) == 1
  let w := if clear then 0 else second + (if host then 1 else 0)
  let r := if clear then 0 else rp + (if take then 1 else 0)
  let front := if rp.truncate 2 == 0 then m0 else if rp.truncate 2 == 1 then m1
    else if rp.truncate 2 == 2 then m2 else m3
  write 3 m3 ++ write 2 m2 ++ write 1 m1 ++ write 0 m0 ++ r ++ w ++ front ++
    BitVec.ofBool empty ++ BitVec.ofBool full ++ level

theorem fifo_matches (rst flush push : BitVec 1) (din : BitVec 16) (push2 : BitVec 1)
    (din2 : BitVec 16) (pop : BitVec 1) (wp rp : BitVec 3)
    (a b c d : BitVec 16) (u : BitVec 256) (valid : wp - rp ≤ 4) :
    rtl_fifo rst flush push din push2 din2 pop wp rp a b c d u =
      fifo rst flush push din push2 din2 pop wp rp a b c d := by
  unfold rtl_fifo fifo
  bv_decide

theorem fifo_preserves_capacity (rst flush push : BitVec 1) (din : BitVec 16)
    (push2 : BitVec 1) (din2 : BitVec 16) (pop : BitVec 1) (wp rp : BitVec 3)
    (a b c d : BitVec 16) (u : BitVec 256) (valid : wp - rp ≤ 4) :
    let next := rtl_fifo rst flush push din push2 din2 pop wp rp a b c d u
    next.extractLsb' 21 3 - next.extractLsb' 24 3 ≤ 4 := by
  rw [fifo_matches _ _ _ _ _ _ _ _ _ _ _ _ _ _ valid]
  unfold fifo
  bv_decide

#print axioms divider_matches
#print axioms exact_interval
#print axioms fifo_matches
#print axioms fifo_preserves_capacity

-- Reset is synchronous. Even a previously invalid pointer pair is recovered.
theorem fifo_reset (flush push : BitVec 1) (din : BitVec 16) (push2 : BitVec 1)
    (din2 : BitVec 16) (pop : BitVec 1) (wp rp : BitVec 3)
    (a b c d : BitVec 16) (u : BitVec 256) :
    (rtl_fifo 1 flush push din push2 din2 pop wp rp a b c d u).extractLsb' 21 6 = 0 := by
  unfold rtl_fifo
  bv_decide

-- Overapproximate reachability by allowing arbitrary stored words at each edge.
inductive Reachable : BitVec 3 → BitVec 3 → Prop where
  | reset : Reachable 0 0
  | step (rst flush push : BitVec 1) (din : BitVec 16) (push2 : BitVec 1)
      (din2 : BitVec 16) (pop : BitVec 1) (wp rp : BitVec 3)
      (a b c d : BitVec 16) (u : BitVec 256) (prior : Reachable wp rp) :
      Reachable ((rtl_fifo rst flush push din push2 din2 pop wp rp a b c d u).extractLsb' 21 3)
                ((rtl_fifo rst flush push din push2 din2 pop wp rp a b c d u).extractLsb' 24 3)

theorem capacity_forever {wp rp : BitVec 3} (h : Reachable wp rp) : wp - rp ≤ 4 := by
  induction h with
  | reset => decide
  | step rst flush push din push2 din2 pop wp rp a b c d u _ ih =>
    exact fifo_preserves_capacity rst flush push din push2 din2 pop wp rp a b c d u ih

#print axioms fifo_reset
#print axioms capacity_forever
