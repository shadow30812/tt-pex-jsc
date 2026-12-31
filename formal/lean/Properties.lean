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

-- width_m1 is a five-bit index. Compute the low-width mask by subtracting
-- one from 2^width in 33 bits, including the case width = 32.
def crcStep (rst init : BitVec 1) (w : BitVec 5) (ones : BitVec 1)
    (poly residue r : BitVec 32) (q : BitVec 16) (n : BitVec 5) : BitVec 39 :=
  let mask := (((1 : BitVec 33) <<< (w.zeroExtend 6 + 1)) - 1).truncate 32
  let feedback := ((r >>> w).getLsbD 0 != q.getLsbD 0)
  let advanced := ((r + r) ^^^ (if feedback then poly else 0)) &&& mask
  let next := if rst == 1 then 0 else if init == 1 then
    (if ones == 1 then mask else 0) else if n == 0 then r else advanced
  next ++ (16 - n) ++ BitVec.ofBool (n != 0) ++
    BitVec.ofBool (((r ^^^ residue) &&& mask) == 0)

theorem crc_matches (rst init : BitVec 1) (w : BitVec 5) (ones : BitVec 1)
    (poly residue r : BitVec 32) (q : BitVec 16) (n : BitVec 5) (u : BitVec 256) :
    rtl_crc rst init w ones poly residue r q n u = crcStep rst init w ones poly residue r q n := by
  unfold rtl_crc crcStep
  bv_decide

-- The caller must supply a legal feed count. Model append as addition
-- to the low valid portion, independently of the gate-level OR.
def queueStep (rst feed : BitVec 1) (data : BitVec 16) (k : BitVec 5)
    (q : BitVec 16) (n : BitVec 5) : BitVec 21 :=
  let left := if n == 0 then n else n - 1
  let appended := if feed == 1 then k else 0
  let payload := data &&& (((1 : BitVec 16) <<< appended) - 1)
  if rst == 1 then 0 else (left + appended) ++ ((q >>> 1) + (payload <<< left))

theorem queue_matches (rst feed : BitVec 1) (data : BitVec 16) (k : BitVec 5)
    (q : BitVec 16) (n : BitVec 5) (u : BitVec 256)
    (valid : n ≤ 16) (clean : q >>> n = 0) (fits : k ≤ 16 - n) :
    rtl_queue rst feed data k q n u = queueStep rst feed data k q n := by
  unfold rtl_queue queueStep
  bv_decide

def selected (owner : BitVec 72) (host : BitVec 24) (eng : BitVec 48) (i : Nat) : Bool :=
  let who := owner.extractLsb' (3*i) 3
  if who == 1 then host.getLsbD i else if who == 2 then eng.getLsbD i
  else if who == 3 then eng.getLsbD (24+i) else false

def pinValue (owner : BitVec 72) (host inv : BitVec 24) (eng : BitVec 48) (i : Nat) : Bool :=
  let who := owner.extractLsb' (3*i) 3
  (who != 0 && who < 4) && (selected owner host eng i ^^ inv.getLsbD i)

def pinStep (rst : BitVec 1) (eng dir : BitVec 48) (owner : BitVec 72) (od : BitVec 8)
    (inv host oe : BitVec 24) : BitVec 22 :=
  let value := pinValue owner host inv eng
  let output := fun i => value i && !od.getLsbD i
  let enable := fun i =>
    let who := owner.extractLsb' (3*i) 3
    if od.getLsbD i then who != 0 && who < 4 && !value i else selected owner oe dir i
  if rst == 1 then 0 else
    (BitVec.ofBool (value 18) ++ BitVec.ofBool (value 17) ++ BitVec.ofBool (value 16) ++
     BitVec.ofBool (value 15) ++ BitVec.ofBool (value 14) ++ BitVec.ofBool (value 13)) ++
    packPins enable ++ packPins output
where
  packPins (f : Nat → Bool) : BitVec 8 :=
    BitVec.ofBool (f 7) ++ BitVec.ofBool (f 6) ++ BitVec.ofBool (f 5) ++ BitVec.ofBool (f 4) ++
    BitVec.ofBool (f 3) ++ BitVec.ofBool (f 2) ++ BitVec.ofBool (f 1) ++ BitVec.ofBool (f 0)

theorem pins_match (rst : BitVec 1) (eng dir : BitVec 48) (owner : BitVec 72)
    (od : BitVec 8) (inv host oe : BitVec 24) (u : BitVec 256) :
    rtl_pins rst eng dir owner od inv host oe u = pinStep rst eng dir owner od inv host oe := by
  unfold rtl_pins pinStep pinStep.packPins pinValue selected
  bv_decide

theorem open_drain_low (rst : BitVec 1) (eng dir : BitVec 48) (owner : BitVec 72)
    (od : BitVec 8) (inv host oe : BitVec 24) (u : BitVec 256) :
    (rtl_pins rst eng dir owner od inv host oe u).truncate 8 &&& od = 0 := by
  rw [pins_match]
  unfold pinStep pinStep.packPins pinValue selected
  bv_decide

-- A mask can name engines 2 and 3, which are absent on the two-engine build.
def releases (a : BitVec 2) (m : BitVec 8) : BitVec 2 :=
  let first := a.getLsbD 0 && (m.extractLsb' 2 2 == 0) && (!m.getLsbD 1 || a.getLsbD 1)
  let second := a.getLsbD 1 && (m.extractLsb' 6 2 == 0) && (!m.getLsbD 4 || a.getLsbD 0)
  BitVec.ofBool second ++ BitVec.ofBool first

theorem barrier_matches (a : BitVec 2) (m : BitVec 8) (u : BitVec 256) :
    rtl_barrier a m u = releases a m := by
  unfold rtl_barrier releases
  bv_decide

theorem mutual_wait (a : BitVec 2) (u : BitVec 256) :
    rtl_barrier a 0x33 u = (if a == 3 then 3 else 0) := by
  rw [barrier_matches]
  unfold releases
  bv_decide

-- The decode and retirement signals are arbitrary inputs to this cone.
def syncStep (rst en restart halt stepping releaseNow arr go exec blocked sync retire : BitVec 1) :
    BitVec 3 :=
  let running := en == 1 && (halt == 0 || stepping == 1)
  let clear := rst == 1 || restart == 1 || (sync == 1 && retire == 1)
  let waitHere := exec == 1 && blocked == 1 && sync == 1 && go == 0
  let nextArr := running && !clear && releaseNow == 0 && (arr == 1 || waitHere)
  let nextGo := !clear && (go == 1 || releaseNow == 1)
  BitVec.ofBool nextGo ++ BitVec.ofBool nextArr ++ BitVec.ofBool (arr == 1 && running)

theorem sync0_matches (rst en restart halt stepping releaseNow arr go exec blocked sync retire : BitVec 1)
    (u : BitVec 256) :
    rtl_engine0 rst en restart halt stepping releaseNow arr go exec blocked sync retire u =
    syncStep rst en restart halt stepping releaseNow arr go exec blocked sync retire := by
  unfold rtl_engine0 syncStep
  bv_decide

theorem sync1_matches (rst en restart halt stepping releaseNow arr go exec blocked sync retire : BitVec 1)
    (u : BitVec 256) :
    rtl_engine1 rst en restart halt stepping releaseNow arr go exec blocked sync retire u =
    syncStep rst en restart halt stepping releaseNow arr go exec blocked sync retire := by
  unfold rtl_engine1 syncStep
  bv_decide

#print axioms crc_matches
#print axioms queue_matches
#print axioms pins_match
#print axioms open_drain_low
#print axioms barrier_matches
#print axioms mutual_wait
#print axioms sync0_matches
#print axioms sync1_matches

-- A valid head and zero high bits stay valid after consuming the head
-- and appending at most the advertised room. Reset establishes both.
theorem queue_preserves (rst feed : BitVec 1) (data : BitVec 16) (k : BitVec 5)
    (q : BitVec 16) (n : BitVec 5) (u : BitVec 256)
    (valid : n ≤ 16) (clean : q >>> n = 0) (fits : k ≤ 16 - n) :
    let next := rtl_queue rst feed data k q n u
    let count := next.extractLsb' 16 5
    count ≤ 16 ∧ next.truncate 16 >>> count = 0 := by
  rw [queue_matches _ _ _ _ _ _ _ valid clean fits]
  unfold queueStep
  bv_decide

theorem queue_reset (feed : BitVec 1) (data : BitVec 16) (k : BitVec 5)
    (q : BitVec 16) (n : BitVec 5) (u : BitVec 256) :
    rtl_queue 1 feed data k q n u = 0 := by
  unfold rtl_queue
  bv_decide

#print axioms queue_preserves
#print axioms queue_reset
