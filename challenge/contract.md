# Trial contract

Freeze the chip, transport, assembler and existing compiler at v1.11-submission
(c06920a35c2823db6cece69f492dc14dd320a5e4). The independent setter chooses
a sensor within the E1 interface budget. A separate grader defines the peer
and checks before the first solver receives the packet. Each solver sees
only the supplied interface, ISA, syntax, assembler, I²C source and sensor
specification. Local self-tests are allowed. Preserve the first official
hand-in. At most one second hand-in with category-only feedback. No hidden
vectors, example firmware or repairs before grading. Preserve failures.

All trials use the same 50 MHz clock, wire contract and sensor peer. No
management transfers after setup. Pass requires every case to pass on
SRAM RTL, matching M6 functional gate pad traces and delivery before 640
clocks on RTL. Check direction, value, recovery, retry count and timings.
Count attempts, instruction words, latency from read ACK to push, external
stretch, total service interval and post-setup host transfers separately.
No SDF or analog inference. Each comparison has a different scope.

* **One engine.** Allow one 64-word PEX engine with the same ISA, no
  second engine or runtime assistance. Specializing the I²C target to the
  stated master is allowed. Record assembly failure or pad-test failure.
  A failed implementation does not establish an architectural lower bound.
* **Handwritten.** The pre-existing 63-word target runs unchanged on E0.
  A fresh programmer writes E1 without seeing the test harness.
* **Frozen compiler.** Check whether the v1.11 frontend can express the
  specified sensor without a new backend. Reusing E0 alone earns no
  credit for automatic compilation of the sensor.
* **New compiler.** Develop a restricted backend after seeing the spec.
  Grade its emitted images on exactly the same cases. Report timing and
  capacity refusals, including a deliberately tight budget. Treat this
  as engineering after disclosure, outside the blind score.

All AI roles share a filesystem and model family. Isolation is by fresh
contexts and instructions. Time logs include local testing, exclude
queueing, and are descriptive. No human trial or cross-vendor ranking.
