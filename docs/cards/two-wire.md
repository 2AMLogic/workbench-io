# Two-wire bus card · 10–13 · unbuilt

[Interlock](README.md#hardware-sequence) · [Individual reservations](power.md) · [Single-wire exclusions](field.md)

One uniquely keyed two-way plug **per build**, viewed from outside, left 1 +, right 2 −,
either polarity for DALI. Incompatible ribs, no logic-terminal mate. No common field return
to GND_I. External isolated bus supply or independently powered peer mandatory.

```text
M1 ↔ gated 3.3 V ↔ digital isolation ↔ local driver/sense ↔ A ↔ B ↔ TVS ↔ pair
24V_M → limited isolated DC/DC → 3.3 V_F for control only      separate bus feeder
```

Use [ISO7721F SLLSEP3G pp1,17](https://www.ti.com/lit/ds/symlink/iso7721.pdf) channels
(18.5 ns each way at 3.3 V test conditions). Cross **assert** and a separate GO permit
default low. AND on field side. Cross valid and data separately, gate returns with NORMAL.
Monitor converter, half local logic on MOD_V and external feeder by independent isolated
[voltage witness](README.md#peers-without-a-supply-contact) before either bank closes.
Series DPDT per bank, coils on 5V_M. Inside the banks add a fast bilateral break on
each lead, off unless NORMAL, for any active bias. Drop drive independently before opening.
Use floating bidirectional TVS across the pair, working voltages below, no ground clamp
across isolation. Verify clamp residual, dielectric spacing, feeder current, single faults
and earth paths. No mains circuits, no field certification.

### DALI first

[`dali_master.asm`](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/c018ba5e9cc9c000571c1055af5f2b76cdb8d38a/firmware/asm/dali_master.asm)
uses UIO0 (27) low to sink, high to release. Gate until first high. UIO1 (28) reads
low for low through the inverse path. UO reply stays local. Test level 0x54 and query
to address zero at ~417 µs per half bit. Require <20 µs total edge displacement.

* [Microchip DS90003200A pp4–5](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/90003200A.pdf)
  gives control-device low 0–4.5 V, high 10–22.5 V, up to 250 mA bus, 2 mA per unit.
  Use separate current-limited 16 V feeder, **never raw 24 V**. No extra termination.
* 24 V TVS, 60 V bridge, 60 V NMOS and 1 Ω shunt across rectified output. Limit
  at 270 mA nominal, trip outside 250–290 mA clamp range on fixture, verify pulse SOA.
  Budget 2 V bridge + 0.25 A × 3 Ω total including shunt, switches and contacts =
  2.75 V. Check remote drop too. Compare rectified voltage via 90 kΩ/10 kΩ to
  0.6 V with ±50 mV effective hysteresis, giving 5.5–6.5 V after bridge. Sense
  draws ≤0.225 mA. Verify high and low at both bridge corners. No ballast power.

### Other populations

| Build and pin | Physical circuit and separate supply | Outstanding limit |
|---|---|---|
| 11 `mbus` UO0 (15) TX only, 2400 baud SND_NKE | [Wired M-Bus §4, Fig. 8 and following text](https://m-bus.com/documentation-wired/04-physical-layer) gives nominal **36 V mark, 24 V space**. External isolated feeder limited to 10 mA for one ≤1.5 mA unit. High releases, low enables an 80 V MOSFET shunt regulator across 1/2 (2 V reference, 110k/10k divider, clamp 24 V, 15 mA trip). 40 V TVS, ≥0.5 W shunt, no termination | 24 V alone cannot provide mark. Check 36→24 regulation, recovery <40 µs, feeder and meter. G6K's 30 V load rating does not establish 36 V interruption. **Inhibit** pending rated breaks. No current-response decoder |
| 12 `knx` UO0 (15) TX only, 9600 bit/s | Separate choked TP1 supply, select 29 V. [STKNX DS12399 rev 3 pp5,8–9,12,15–16](https://www.st.com/resource/en/datasheet/stknx.pdf), application network including impedance modulator, drive KNX_TX high 35 µs then low 69 µs for active zero. 20–32 V DC accepted by IC, 21–32 V signaling description. 24 V **on a proper bus** possible. 45 V TVS, no added termination | Verify 6–9 V active dip, equalization up to 45 V, TVS and switch stress, bus unit load and external 30 mA fixture limit. Bare 24 V rail lacks choke. Inhibit pending overshoot qualification. One octet only |
| 13 `ft12` UO0 (15), 19.2 kbaud 8E1 variable frame | Choose isolated [RS-485](rs485.md) simplex on a private pair, A to 1, B to 2. FT1.2 specifies framing here. Separate isolated 3.3 V bias, THVD1450, GO after mark, two 1 Ω shunts and same current trip. TPD2E007 to floating local return. One 120 Ω remote end, optional local T relay. No high-voltage feed | Require independently supplied isolated receiver and verified common mode without a third wire. Check <2 µs edge distortion. **616 words, refused**. No IEC station or reply |

These are distinct [program roles](../protocols.md#industrial). Do not use a passive adapter
between any of the pairs or power any feeder from M1.
