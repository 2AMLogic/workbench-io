// Self-checking simulation of the real grant table in guard.v: every adapter code, supply, level and load limit, and what a
// changing code does to a grant. Prints PASS or the first failures.
//
// What should happen is written here by hand and not taken from grants.vh. A GO that is always high stands in for the routing logic,
// so no output can turn on here. test_guard.v has the routing logic.
`timescale 1ns/1ps
`default_nettype none
module test;
    reg clk = 0; always #83.3 clk = !clk;
    reg sck = 0, mosi = 0, ss = 1, pd = 1, xarm = 0, aclk = 0; reg [6:0] fcode = 0, wcode = 0;
    wire q, load, ick, idq, rclkp, pen, e1, e5, eh, lock, rsg, oe, oen;
    wire #5000 u1 = e1; wire #5000 u5 = e5;
    reg [15:0] sr; always @(negedge load or posedge ick) if (!load) sr = {1'b0, ~wcode, 1'b0, ~fcode}; else sr = {sr[14:0], 1'b0};
    always @(fcode or wcode) if (!load) sr = {1'b0, ~wcode, 1'b0, ~fcode};
    assign #20 idq = sr[15];
    guard #(.BIAS(20), .RISE(60)) dut (clk, sck, mosi, ss, q, load, ick, idq, 1'b1, 1'b1, pd, 1'b1, 1'b1, u1, !u5, 1'b1, 1'b1, 1'b1, 1'b1, 1'b1, xarm, aclk, 1'b1, 1'b0,
        rclkp, pen, e1, e5, eh, lock, rsg, oe, oen);
    localparam REFUSED = 4, IDENT = 3, VOLTS = 6, STALE = 12, BUDGET = 13, FINE = 0;
    localparam HV = 2'd0, TARGET = 2'd1, HOUSE = 2'd2, MARK = 2'd3;
    integer errors = 0, accepted = 0, i, a, b, c, n; reg [79:0] sent; reg ever = 0; realtime when_, slowest = 0; reg [7:0] e;
    task check(input ok, input [8*60:1] what); if (!ok) begin errors = errors + 1; if (errors == 20) $finish; if (errors < 20) $display("FAIL %0s at %0t: fast %h wide %h word %h reason %0d", what, $time, fcode, wcode, sent, dut.reason); end endtask

    // The eight drawn adapters, the RJ45 and loose wires: the code each needs, and one of its entries with a request that is allowed
    reg [6:0] af [0:9], aw [0:9]; reg [7:0] ae [0:9]; reg [1:0] am [0:9]; reg [5:0] al [0:9]; reg [2:0] as_ [0:9];
    task kind(input integer k, input [6:0] f, input [6:0] w, input [7:0] who, input [1:0] m, input [5:0] l, input [2:0] s); begin af[k] = f; aw[k] = w; ae[k] = who; am[k] = m; al[k] = l; as_[k] = s; end endtask
    // Every entry number that belongs to adapter k
    function mine(input integer k, input [7:0] who);
        case (k)
            0: mine = who >= 8'h01 && who <= 8'h14;
            1: mine = who >= 8'h20 && who <= 8'h22;
            2: mine = who == 8'h28;
            3: mine = who >= 8'h30 && who <= 8'h32;
            4: mine = who >= 8'h38 && who <= 8'h3d;
            5: mine = who >= 8'h40 && who <= 8'h45;
            6: mine = who == 8'h48 || who == 8'h49;
            7: mine = who >= 8'h50 && who <= 8'h53;
            8: mine = who == 8'h58 || who == 8'h59;
            default: mine = (who >= 8'h81 && who <= 8'h94) || (who >= 8'hb0 && who <= 8'hb2) || (who >= 8'hb8 && who <= 8'hbd) || (who >= 8'hc0 && who <= 8'hc5) || who == 8'hc8 || who == 8'hc9;
        endcase
    endfunction
    // Every code in adapters.csv, by hand, with the headers it may be on
    reg [6:0] fcodes [0:37], wcodes [0:5];
    initial begin
        {fcodes[0], fcodes[1], fcodes[2], fcodes[3], fcodes[4], fcodes[5], fcodes[6], fcodes[7], fcodes[8], fcodes[9]} = {7'h01, 7'h04, 7'h08, 7'h10, 7'h64, 7'h38, 7'h58, 7'h40, 7'h07, 7'h0b};
        {fcodes[10], fcodes[11], fcodes[12], fcodes[13], fcodes[14], fcodes[15], fcodes[16], fcodes[17], fcodes[18], fcodes[19]} = {7'h13, 7'h23, 7'h43, 7'h0d, 7'h15, 7'h45, 7'h19, 7'h29, 7'h49, 7'h31};
        {fcodes[20], fcodes[21], fcodes[22], fcodes[23], fcodes[24], fcodes[25], fcodes[26], fcodes[27], fcodes[28], fcodes[29]} = {7'h51, 7'h61, 7'h0e, 7'h16, 7'h26, 7'h46, 7'h1a, 7'h2a, 7'h4a, 7'h32};
        {fcodes[30], fcodes[31], fcodes[32], fcodes[33], fcodes[34], fcodes[35], fcodes[36], fcodes[37]} = {7'h52, 7'h62, 7'h1c, 7'h2c, 7'h4c, 7'h34, 7'h54, 7'h01};
        {wcodes[0], wcodes[1], wcodes[2], wcodes[3], wcodes[4], wcodes[5]} = {7'h02, 7'h20, 7'h15, 7'h25, 7'h2a, 7'h02};
    end

    // A request as the I/O controller sends it, and the same put straight into the guard's register, which saves simulation time
    task build(input [7:0] who, input [1:0] m, input [5:0] l, input [9:0] io, input [9:0] five, input [6:0] f, input [6:0] w, input [2:0] s);
        sent = {who, dut.last + 8'd1, m, l, io, five, 4'h0, f, w, s, 7'h5A, 8'h00}; endtask
    task send; begin ss = 0; #1000 for (i = 79; i >= 0; i = i - 1) begin mosi = sent[i]; #500 sck = 1; #500 sck = 0; end #1000 ss = 1; #1500; end endtask
    task poke; begin @(negedge clk) dut.word = sent; force dut.commit = 1'b1; @(negedge clk) release dut.commit; dut.commit = 0; @(negedge clk); end endtask
    task stop; begin if (dut.state != 0 && dut.state != 5) poke; #4000; check({e1, e5, eh, oe} == 0, "off after the end"); end endtask
    // Send it, and compare the answer with what is expected. Then end the grant
    task try(input [3:0] why, input [8*60:1] what); begin
        poke; check(why == FINE ? dut.state == 1 : dut.state == 5 && dut.reason == why, what);
        if (why == FINE) accepted = accepted + 1; else begin xarm = 1; aclk = 1; #700 aclk = 0; #700 check({e1, e5, eh, oe, lock} == 0 && pen, "a refusal turns something on"); xarm = 0; end
        stop; end endtask
    task fit(input [6:0] f, input [6:0] w); begin fcode = f; wcode = w; #150000; end endtask
    task usual(input integer k); build(ae[k], am[k], al[k], 0, 0, af[k], aw[k], as_[k]); endtask
    task begin_(input integer k, input [8*60:1] what); begin usual(k); poke; #20000 check(dut.state == 3 && {e5, e1} == as_[k][1:0] && !eh, what); end endtask
    always @(posedge oe or posedge lock) ever = 1;
    initial begin #500_000_000 $display("FAIL: still waiting for something"); $finish; end

    initial begin
        kind(0, 7'h01, 0, 8'h01, HOUSE, 33, 1); kind(1, 7'h04, 0, 8'h20, HOUSE, 33, 1); kind(2, 7'h08, 0, 8'h28, HOUSE, 33, 3); kind(3, 7'h10, 0, 8'h30, HOUSE, 33, 1); kind(4, 7'h64, 0, 8'h38, HOUSE, 33, 1);
        kind(5, 7'h38, 0, 8'h40, HOUSE, 33, 1); kind(6, 7'h58, 0, 8'h48, TARGET, 33, 0); kind(7, 0, 7'h02, 8'h50, MARK, 0, 0); kind(8, 0, 0, 8'h58, TARGET, 33, 0); kind(9, 0, 0, 8'h81, TARGET, 33, 0);
        #200000;
        // --- all 128 codes on each header. An adapter's request passes only with its own code. The planned adapters' codes never pass
        for (c = 0; c < 256; c = c + 1) begin
            if (c[7]) fit(0, c[6:0]); else fit(c[6:0], 0);
            for (a = 0; a < 10; a = a + 1) begin
                usual(a); sent[31:18] = {fcode, wcode};                                     // the code that is there, with this adapter's entry
                try(fcode == af[a] && wcode == aw[a] ? FINE : REFUSED, "code and entry");
                if (fcode != af[a] || wcode != aw[a]) begin usual(a); try(IDENT, "code other than asked for"); end
            end
        end
        check(accepted == 8 + 2 * 2, "eight codes pass for one adapter each, and no adapter for two, once for each header");
        // --- all 256 entry numbers with each adapter: only its own programs. The RJ45 and loose wires share having no adapter
        for (a = 0; a < 10; a = a + 1) begin
            fit(af[a], aw[a]);
            for (c = 0; c < 256; c = c + 1) begin
                e = c; build(e, am[a], am[a] == MARK ? 0 : a == 4 || a == 5 || mine(8, e) ? 33 : 50, 0, 0, af[a], aw[a], as_[a]);
                try(mine(a, e) || (a >= 8 && (mine(8, e) || mine(9, e))) ? FINE : REFUSED, "entry number");
            end
        end
        // --- two adapters: each code of one header with each of the other, so also the two that exist for both headers
        for (a = 0; a < 37; a = a + 1) for (b = 0; b < 5; b = b + 1) begin
            fit(fcodes[a], wcodes[b]);
            for (c = 0; c < 10; c = c + 1) begin usual(c); try(IDENT, "one of two adapters is not in the request"); usual(c); sent[31:18] = {fcode, wcode}; try(REFUSED, "two adapters"); end
        end
        // --- supplies. s is {VCC_HV, 5V_SW, VCC_IO}
        for (a = 0; a < 10; a = a + 1) begin
            fit(af[a], aw[a]);
            for (b = 0; b < 32; b = b + 1) begin                                              // each mode with each set of supplies
                build(ae[a], b[4:3], b[4:3] == HV || b[4:3] == MARK ? 0 : 33, 0, 0, af[a], aw[a], b[2:0]);
                case (a)
                    0: n = b == {TARGET, 3'd0} || b == {HOUSE, 3'd1} || b == {HOUSE, 3'd3};
                    1, 3, 4, 5: n = b == {HOUSE, 3'd1};
                    2: n = b == {HOUSE, 3'd3};
                    7: n = b == {MARK, 3'd0};
                    default: n = b == {TARGET, 3'd0};
                endcase
                try(n ? FINE : REFUSED, "mode and supplies");
            end
            usual(a); sent[32] = 1; try(REFUSED, "a spare bit is set");
        end
        // --- levels, in 0.1 V
        for (a = 0; a < 64; a = a + 1) begin
            fcode = 7'h01; if (a == 0) #150000;
            build(8'h01, HOUSE, a, 0, 0, 7'h01, 0, 1);  try(a >= 25 && a <= 50 ? FINE : VOLTS, "VCC_IO from the board is 2.5 to 5 V");
            build(8'h01, TARGET, a, 0, 0, 7'h01, 0, 0); try(a >= 12 && a <= 50 ? FINE : VOLTS, "reference from the target is 1.2 to 5 V");
            build(8'h07, HOUSE, a, 0, 0, 7'h01, 0, 1);  try(a == 50 ? FINE : VOLTS, "ws2812 needs 5 V");
        end
        for (a = 0; a < 64; a = a + 1) begin fcode = 7'h64; if (a == 0) #150000; build(8'h38, HOUSE, a, 0, 0, 7'h64, 0, 1); try(a == 33 ? FINE : VOLTS, "Pmod is 3.3 V only"); end
        for (a = 0; a < 64; a = a + 1) begin fcode = 7'h38; if (a == 0) #150000; build(8'h40, HOUSE, a, 0, 0, 7'h38, 0, 1); try(a == 33 ? FINE : VOLTS, "Qwiic is 3.3 V only"); end
        for (a = 0; a < 64; a = a + 1) begin fcode = 7'h04; if (a == 0) #150000; build(8'h20, HOUSE, a, 0, 0, 7'h04, 0, 1); try(a >= 30 && a <= 50 ? FINE : VOLTS, "RS-485 is 3 to 5 V"); end
        for (a = 0; a < 64; a = a + 1) begin fcode = 0; if (a == 0) #150000; build(8'h81, TARGET, a, 0, 0, 0, 0, 0); try(a >= 12 && a <= 50 ? FINE : VOLTS, "loose wires are 1.2 to 5 V");
            build(8'h58, TARGET, a, 0, 0, 0, 0, 0); try(a == 33 ? FINE : VOLTS, "the RJ45 reference is 3.3 V"); end
        // --- loads, in mA
        fit(7'h01, 0);
        build(8'h01, HOUSE, 50, 380, 0, 7'h01, 0, 1);   try(FINE, "VCC_IO at its limit");     build(8'h01, HOUSE, 50, 381, 0, 7'h01, 0, 1);   try(BUDGET, "VCC_IO above its limit");
        build(8'h01, HOUSE, 50, 25, 475, 7'h01, 0, 3);  try(FINE, "5V_SW at both limits");    build(8'h01, HOUSE, 50, 0, 476, 7'h01, 0, 3);   try(BUDGET, "5V_SW above its limit");
        build(8'h01, HOUSE, 50, 250, 250, 7'h01, 0, 3); try(FINE, "both at the shared limit"); build(8'h01, HOUSE, 50, 251, 250, 7'h01, 0, 3); try(BUDGET, "1 mA above the shared limit");
        build(8'h01, HOUSE, 50, 300, 300, 7'h01, 0, 3); try(BUDGET, "each rail is fine alone, both are not"); build(8'h01, HOUSE, 50, 1023, 1023, 7'h01, 0, 3); try(BUDGET, "the largest numbers");
        build(8'h01, HOUSE, 50, 0, 1, 7'h01, 0, 1);     try(BUDGET, "a load on a supply that is not asked for"); build(8'h01, TARGET, 50, 1, 0, 7'h01, 0, 0); try(BUDGET, "a load on the board with the target's own supply");
        pd = 0; #2000;
        build(8'h01, HOUSE, 50, 135, 0, 7'h01, 0, 1);   try(FINE, "VCC_IO on USB alone");     build(8'h01, HOUSE, 50, 136, 0, 7'h01, 0, 1);   try(BUDGET, "VCC_IO above USB alone");
        build(8'h01, HOUSE, 50, 0, 155, 7'h01, 0, 3);   try(FINE, "5V_SW on USB alone");      build(8'h01, HOUSE, 50, 0, 156, 7'h01, 0, 3);   try(BUDGET, "5V_SW above USB alone");
        build(8'h01, HOUSE, 50, 60, 86, 7'h01, 0, 3);   try(FINE, "both on USB alone");       build(8'h01, HOUSE, 50, 60, 87, 7'h01, 0, 3);   try(BUDGET, "both above USB alone");
        fit(7'h10, 0);                                                                       // the adapter takes 2 mA of it
        build(8'h30, HOUSE, 50, 133, 0, 7'h10, 0, 1);   try(FINE, "1-Wire on USB alone");     build(8'h30, HOUSE, 50, 134, 0, 7'h10, 0, 1);   try(BUDGET, "1-Wire above USB alone");
        pd = 1; #2000;
        build(8'h30, HOUSE, 50, 378, 0, 7'h10, 0, 1);   try(FINE, "1-Wire at the limit");     build(8'h30, HOUSE, 50, 379, 0, 7'h10, 0, 1);   try(BUDGET, "the adapter's own load counts");
        fit(7'h04, 0); build(8'h20, HOUSE, 50, 1, 0, 7'h04, 0, 1); try(BUDGET, "no supply reaches the RS-485 terminals"); pd = 0; #2000; usual(1); try(FINE, "RS-485 on USB alone");
        fit(7'h08, 0); usual(2); try(FINE, "CAN on USB alone"); pd = 1; #2000; build(8'h28, HOUSE, 50, 0, 1, 7'h08, 0, 3); try(BUDGET, "no supply reaches the CAN terminals");
        // --- a contact that changes during a grant: each one of the seven on both headers, at a time that moves through the scan
        for (a = 0; a < 10; a = a + 1) for (b = 0; b < 14; b = b + 1) begin
            fit(af[a], aw[a]); begin_(a, "granted"); #(((a * 14 + b) * 1237) % 21325);
            when_ = $realtime; if (b < 7) fcode[b] = !fcode[b]; else wcode[b - 7] = !wcode[b - 7];
            @(dut.state) if ($realtime - when_ > slowest) slowest = $realtime - when_;
            #4000 check(dut.state == 5 && dut.reason == IDENT && {e1, e5, eh} == 0, "revoked by one contact");
            {wcode, fcode} = {aw[a], af[a]}; #200000 check(dut.state == 5 && {e1, e5, eh} == 0 && pen, "the code is back, the grant is not");
            poke; check(dut.state == 5 && dut.reason == STALE, "the same request again"); begin_(a, "a fresh request"); stop;
        end
        // from one adapter to another without a pause, and to none
        for (a = 0; a < 7; a = a + 1) for (b = 0; b < 7; b = b + 1) if (a != b) begin
            fit(af[a], 0); begin_(a, "granted"); fcode = af[b]; #70000 check(dut.state == 5 && dut.reason == IDENT, "another adapter"); usual(a); #150000 try(IDENT, "the first adapter is gone");
        end
        for (a = 0; a < 7; a = a + 1) begin fit(af[a], 0); begin_(a, "granted"); fcode = 0; #70000 check(dut.state == 5 && dut.reason == IDENT, "pulled out"); #150000 usual(a); try(IDENT, "nothing there"); usual(9); try(FINE, "loose wires afterwards, asked for by name"); end
        check(slowest > 30000 && slowest <= 400 * 166.6, "the detection window is 400 clocks"); $display("slowest revocation %0.1f us", slowest / 1000);
        // --- a contact that never settles: each scan differs from the one before, so no new code is ever read
        fit(7'h01, 0); begin_(0, "granted"); for (n = 0; n < 6; n = n + 1) begin fcode = 7'h00; #21325 fcode = 7'h01; #21325; end
        check(dut.state == 5 && dut.reason == IDENT, "an unsteady contact ends the grant"); check(dut.fid == 7'h01, "although the last steady code is the right one");
        #150000 usual(0); for (n = 0; n < 6; n = n + 1) begin fcode = 7'h00; #21325 fcode = 7'h01; #21325; end usual(0); try(IDENT, "no grant while it is unsteady");
        // one bad reading alone is taken as noise. This is a limit of the method, not a goal
        fit(7'h01, 0); begin_(0, "granted"); @(negedge load) fcode = 7'h00; @(posedge load) #100 fcode = 7'h01; #200000 check(dut.state == 3, "one bad reading"); stop;
        // --- two requests through the pins, with the serial number of each
        fit(7'h01, 0); usual(0); send; check(dut.state != 5 && dut.state != 0, "sent over SPI"); send; #5000 check(dut.state == 0, "the same word ends it"); send; check(dut.state == 5 && dut.reason == STALE, "and cannot start it again");
        for (n = 0; n < 300; n = n + 1) begin usual(0); try(FINE, "the serial number wraps"); end
        usual(0); sent[71:64] = dut.last + 8'd2; n = dut.last; try(STALE, "a serial number is missing"); check(dut.last == n, "a stale word does not use one up"); usual(0); try(FINE, "the next number");
        check(!ever, "an output or LOCK turned on");
        if (errors == 0) $display("PASS"); else $display("FAIL: %0d", errors); $finish;
    end
endmodule
