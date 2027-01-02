"""Joined contact transient and sampled short detector for docs/front-end.md.

ngspice behavioural switches, then a local 100 MHz monitor driven by the
worst simulated transition in each band. All detector times below are ns.
"""
import itertools
import math
import sys

if __package__:
    from . import ports, spice
else:
    import ports, spice


# SCES934A pp5–7. Conservative source and sink limits in A at the tested rails.
DC_LIMIT = {rail: ports.shifter_limit(rail) for rail in ports.SHIFTER}
PARK = ports.PARK


def contact(rail, pf, corner, bias=True, park=PARK, pull=0):
    """One joined contact. pull adds a resistor from the steady rail to the cell."""
    high = rail > 5.5
    # First command at 1 us, reverse at 5 us. High stage blanks both
    # transistors for 100 ns. A 0 V ammeter sees either drive path.
    return spice.run(f"""joined cell
.model sw SW(RON=1 ROFF=1e11 VT=0.5 VH=0.05)
.model sch D(IS=1e-7 N=1.05 RS=1)
Vlow low 0 {int(not high)}
Vhigh high 0 {int(high)}
Vdata data 0 PWL(0 0 1u 0 1.001u {rail} 5u {rail} 5.001u 0)
Soutput data sh low 0 sw
Rpark sh 0 {park}
Csh sh 0 8p
Vclamp clamp 0 5.5
Dpos sh clamp sch
Dneg 0 sh sch
Rseries sh u {220 * corner + 8}
Sblock u cell low 0 sw
Cblock u cell 2p
* Unused high stage parked by diode. Keep output blocking diode fitted.
Vbias bias 0 {5.5 if bias else 0}
Vsource source 0 {rail if high else 0}
Dbias bias vh sch
Drail source vh sch
Chold vh 0 1n
Rbleed vh 0 497k
Vup up 0 PWL(0 0 1.1u 0 1.101u {int(high)} 5u {int(high)} 5.001u 0)
Vdown down 0 PWL(0 {int(high)} 1u {int(high)} 1.001u 0 5.1u 0 5.101u {int(high)})
Sup vh drain up 0 sw
Dbody drain vh sch
Rhigh drain anode {470 * corner + 10}
Dout anode cell sch
* High-band discharge, 150 ohm sink and 80 to 100 mA active limit.
Bsink cell 0 I=v(down)*min(max(v(cell)/{150 * corner + 1},0),{0.08 if corner > 1 else 0.1})
{f"Vpull rail 0 {rail}{chr(10)}Rpull rail cell {pull}" if pull else "* No pull selected"}
Vprobe cell pad 0
Cload pad 0 {pf}p
Rinput pad 0 {ports.DIVIDER}
.tran 1n 9u 0 1n
.control
run
meas tran rise WHEN v(pad)={0.7*rail} RISE=1
meas tran fall WHEN v(pad)={0.3*rail} FALL=1
meas tran top FIND v(pad) AT=4.99u
meas tran bottom FIND v(pad) AT=8.99u
meas tran source_peak MAX i(Vprobe)
meas tran sink_peak MIN i(Vprobe)
meas tran dc_high FIND i(Vdata) AT=4.99u
meas tran dc_low FIND i(Vdata) AT=8.99u
meas tran shmax MAX v(sh)
meas tran shmin MIN v(sh)
meas tran parked FIND v(vh) AT=0.99u
quit
.endc
.end
""")


def steady_load(run):
    """Shifter current in either settled state, including the local parking path."""
    return max(abs(run["dc_high"]), abs(run["dc_low"]))


def off_path(stuck=(), reverse=False):
    """Stale high and pull versus a dead input, or a live pad versus a dead cell.

    Place the clamp behind both series stages on the receiving side. Force
    the transmitting side high even after all other permits have dropped.
    """
    sending, receiving = ("pad", "cell") if reverse else ("cell", "pad")
    return spice.run(f"""off-state path
Vhigh high 0 5.313
Rstale high {sending} 220
Rpull high {sending} 2178
Va a 0 {int("A" in stuck)}
Vb b 0 {int("B" in stuck)}
.model bank SW(RON=15 ROFF=1e11 VT=0.5 VH=0.05)
Sa cell middle a 0 bank
Sb middle pad b 0 bank
Rbleed middle 0 1meg
Vprobe {receiving} input 0
.model clamp D(IS=1e-9)
Dinput input dead clamp
Rload dead 0 10k
.tran 1n 10n
.control
run
meas tran injection MAX i(Vprobe)
meas tran backfeed MAX v(dead)
quit
.endc
.end
""")


def protections():
    old = steady_load(contact(1.2, 50, 1.01, park=10_000))
    if old <= DC_LIMIT[1.2]:
        raise ValueError("missed 10 kohm shifter overload")
    print(f"10 kohm control: {old*1e6:.1f} uA exceeds 100 uA at 1.2 V")
    # Qualify at the top of the whole 1.2 V range, with minimum parking
    # resistance and a separate allowance for leakage through the routed path.
    top = ports.VL_1V2[1]
    internal = steady_load(contact(top, 50, 0.99, park=PARK * 0.99))
    spare = DC_LIMIT[1.2] - internal - ports.LEAK - ports.BLEED
    if spare < ports.LOAD_1V2:
        raise ValueError("insufficient 1.2 V DC margin")
    print(f"{top:g} V: {internal*1e6:.1f} uA internal, {spare*1e6:.1f} uA left after leakage")
    # A 1.22 V reference less the 1% feed drop, with a strong pull selected.
    followed = steady_load(contact(1.2078, 50, 1.01, pull=2222))
    if followed <= DC_LIMIT[1.2]:
        raise ValueError("missed followed-reference pull overload")
    print(f"2222 ohm pull on a followed 1.22 V reference: {followed*1e6:.1f} uA, refuse")
    for reverse in (False, True):
        for stuck in ((), ("A",), ("B",), ("A", "B")):
            result = off_path(stuck, reverse)
            if len(stuck) == 2:
                if result["backfeed"] < 4:
                    raise ValueError("missing backfeed control")
            elif result["backfeed"] > 1e-6 or result["injection"] > 100e-12:
                raise ValueError(f"unexpected backfeed {stuck}: {result}")
    # With the output blocking diode fitted, the idle bias changes the
    # parked voltage, but the contact no longer has to charge VH either way.
    off, on = (contact(5, 50, 1.01, bias=b) for b in (False, True))
    if off["parked"] >= 0.1 or on["parked"] <= 5 or abs(off["rise"] - on["rise"]) > 1e-9:
        raise ValueError("idle stage isolation")
    print(f"Idle VH {off['parked']:.2f} / {on['parked']:.2f} V. Both first rises within 1 ns.")
    # Partial overloads still read high. Test a separate steady-current
    # comparator after the charging window, even with zero mismatch score.
    for voltage, series, load, limit in ((3.3, 260, 1000, 0.002), (25.2, 480, 2000, 0.008)):
        amps = voltage / (series + load)
        if not (amps * load > 0.7 * voltage and amps > limit):
            raise ValueError("current-only overload control")
        print(f"{voltage} V overload: {amps*load:.2f} V reads high, {amps*1000:.2f} mA trips {limit*1000:g} mA")


TICK = 10
LIMIT = 5000
# Locked monitor settings, in ns. The unmasked high stage has no low-band rate guard.
MIN_DWELL = {0: 0, 140: 160, 200: 250}
PATTERNS = ("0", "1", "01", "0011", "00011101", "001", "110", "0001", "1110")


class Readback:
    """Two saturating scores, one per commanded level, and a set-dominant latch.

    Agreement only clears a score while driving the same level that raised it.
    A contact stuck low always agrees with a low, which proves nothing about
    the next high. With one shared score that agreement hid sparse contention.
    """

    def __init__(self, dwell=0):
        self.dwell = dwell
        self.last_edge = -math.inf
        self.scores = [0, 0]
        self.latched = False

    @property
    def score(self):
        return max(self.scores)

    def transition(self, now):
        # The command edge detector runs even while mismatch sampling is blanked.
        if now - self.last_edge < self.dwell:
            self.latched = True
        self.last_edge = now

    def sample(self, command, read, masked=False):
        # A released line has no expected level and says nothing about a drive.
        if self.latched or masked or command is None:
            return
        change = 3 if command != read else -1
        self.scores[command] = max(0, self.scores[command] + change)
        self.latched = self.scores[command] * TICK >= 3 * LIMIT

    def recover(self, *, user, off):
        if user and off:
            self.last_edge = -math.inf
            self.scores = [0, 0]
            self.latched = False


def contention_limit(period, blank):
    """Bound opposed time (ns) for a minimum dwell, at any sampling phase."""
    samples = math.floor((period - blank) / TICK)
    if samples < 1:
        return math.inf
    # Each full interval loses its mask and less than one tick to phase.
    # If the fault starts after the first mask, the partial first interval
    # may give fewer samples. Its uncounted tail costs at most one extra tick.
    intervals = math.ceil(LIMIT / (samples * TICK))
    return LIMIT + intervals * (blank + TICK) + TICK


def opposed_time(bits, period, short, start, stop):
    """Integrate the actual commands over [start, stop), including masked time."""
    return math.fsum(min(stop, (i + 1) * period) - max(start, i * period)
                     for i in range(math.floor(start / period), math.ceil(stop / period))
                     if bits[i % len(bits)] != short)


def monitor(bits, rate, delays, blank=0, short=None, start=0, released=False, *, phase=0):
    """Cycle model. A released open drain has no expected logic level.

    The counter uses thirds of a tick. Saturate at zero, latch at 5 us.
    Phase is the time of the first sample. Return peak score (ns), trip
    time from short (ns) and actual opposed time through the detecting tick.
    """
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("rate must be finite and positive")
    if not 0 <= phase < TICK:
        raise ValueError("sample phase outside the clock period")
    period = 1e6 / rate  # kbit/s
    bits = tuple(map(int, bits))
    bit = bits[-1]
    changed = -math.inf
    counter = Readback(MIN_DWELL[blank])
    index = 0
    peak = 0
    trip = None
    # Long enough to reach the contention limit with one opposed bit per pattern.
    bound = contention_limit(max(period, counter.dwell), blank)
    span = (bound + 2 * period) * len(bits) if math.isfinite(bound) else 0
    for tick in range(0, math.ceil(start + max(200_000, 64 * period, span)), TICK):
        now = tick + phase
        # Check actual command intervals, including edges between sample ticks.
        while index * period <= now and not counter.latched:
            command = bits[index % len(bits)]
            if command != bit:
                if not released:
                    counter.transition(index * period)
                bit, changed = command, index * period
            index += 1
        elapsed = now - changed
        read = bit ^ (elapsed < delays[bit])
        if short is not None and now >= start:
            read = short
        counter.sample(None if released else bit, read, elapsed < blank)
        peak = max(peak, counter.score)
        if counter.latched:
            trip = now + TICK - start
            break
    conducting = 0
    if short is not None and not released and now + TICK > start:
        conducting = opposed_time(bits, period, short, start, now + TICK)
    return peak * TICK / 3, trip, conducting


def study():
    worst = {False: [0, 0], True: [0, 0]}
    cases = [(v, 50) for v in (1.2, 1.8, 3.3, 5)] + list(itertools.product((11.5, 25.2), (200, 1000)))
    for rail, pf in cases:
        high = rail > 5.5
        runs = [contact(rail, pf, factor, park=PARK * park)
                for factor, park in itertools.product((0.99, 1.01), repeat=2)]
        def maximum(key):
            return max(m[key] for m in runs)
        def minimum(key):
            return min(m[key] for m in runs)
        rise = math.ceil(maximum("rise") * 1e9 - 1000)
        fall = math.ceil(maximum("fall") * 1e9 - 5000)
        worst[high] = list(map(max, worst[high], [fall, rise]))
        peak = max(maximum("source_peak"), -minimum("sink_peak"))
        dc = max(map(steady_load, runs))
        if not high and dc > DC_LIMIT[rail]:
            raise ValueError(f"steady shifter overload at {rail} V: {dc} A")
        load = "—" if high else f"{dc*1e6:.1f} µA"
        if (minimum("top") < 0.7 * rail or maximum("bottom") > 0.3 * rail
                or minimum("shmin") < -0.5 or maximum("shmax") > (6.5 if high else rail + 0.5)
                or (not high and minimum("parked") < 5.0) or peak > (0.101 if high else 0.025)
                or not 0 < min(rise, fall) <= max(rise, fall) <= (900 if high else 25)):
            raise ValueError(f"contact limits at {rail} V, {pf} pF: {runs}")
        yield (f"| {rail:g} V | {pf} pF | {rise} ns | {fall} ns | {peak*1000:.1f} mA | "
               f"{load} | {minimum('shmin'):.2f} to {maximum('shmax'):.2f} V | {minimum('top'):.2f} V |")
    # 3.3 V loaded contact: 13 ns shifter + 60 ns edge + 55 ns sense
    # + 10 ns synchronizer uncertainty. Slow shifter gets a longer mask.
    for name, delays, blank, rate, vmax, imax in (
            ("Low", (138, 138), 140, 6250, 5.313, 0.035),
            ("1.2 V", (182, 182), 200, 4000, 1.212, 0.035),
            *(("High", [t + 150 for t in worst[True]], 0, rate, 25.45, 0.100)
              for rate in (230.4, 250, 500))):
        results = [monitor(bits, rate, delays, blank) for bits in PATTERNS]
        trips = sum(t is not None for _, t, _ in results)
        peak = max(p for p, _, _ in results)
        if (rate == 500) != bool(trips) or monitor("1", rate, delays, blank, 0, released=True)[1] is not None:
            raise ValueError(f"false-trip control {name} {rate}: {results}")
        if blank and monitor("01", 10_000, delays, blank, short=0)[1] != 100 + TICK:
            raise ValueError(f"masked rate fault {name}")
        if trips:
            yield f"| {name} | {rate:g} | {peak:.2f} ns | {trips} false trips, refuse | — | — |"
            continue
        # Both polarities and 16 offsets over two bits, including contention in
        # only 1/3 and 1/4 of the bits. A same-level short draws no current.
        faults = [monitor(bits, rate, delays, blank, short, round(i * 2e6 / rate / 16))
                  for bits, short, i in itertools.product(PATTERNS, (0, 1), range(16)) if str(1 - short) in bits]
        allowed = contention_limit(1e6 / rate, blank)
        if len(faults) != 256 or any(t is None or t <= 0 or on > allowed for _, t, on in faults):
            raise ValueError(f"undetected short {name} {rate}")
        latest = max(t for _, t, _ in faults)
        # Add readback latency and two clock ticks, then independent gate turn-off.
        detection = latest + max(delays) + 2 * TICK
        cutoff = detection + 360
        energy = vmax * imax * (allowed + max(delays) + 2*TICK + 360) / 1000
        yield (f"| {name} | {rate:g} | {peak:.2f} ns | {detection/1000:.3f} µs | "
               f"{cutoff/1000:.3f} µs | {math.ceil(100*energy)/100:.2f} µJ |")


if __name__ == "__main__":
    protections()
    rows = list(study())
    print(*rows, sep="\n")
    if "--check" in sys.argv and len(rows) != 13:
        sys.exit("missing joined cell cases")
