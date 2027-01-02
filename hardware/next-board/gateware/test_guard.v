// Self-checking simulation of guard.v with the real routing logic beside it: order, faults, and the match between grant and route.
// Prints PASS or the first failures. test_next_board.py runs it with grants.vh plus one made-up entry, 7E, which allows VCC_HV:
// no real entry may have that supply yet. test_grants.v checks the real table against every adapter code.
`timescale 1ns/1ps
`default_nettype none
module test;
    reg clk = 0; always #83.3 clk = !clk;
    reg fclk = 0; always #31.25 fclk = !fclk;
    reg sck = 0, mosi = 0, ss = 1, fss = 1, pwr = 1, rails = 1, pd = 1, vls = 1, vll = 1, flt = 1, hvf = 1, ff = 1, win = 1, xarm = 0, aclk = 0, rsig = 0;
    reg [2:0] outside = 0; reg [6:0] fcode = 7'b0000001, wcode = 0; reg [2:0] dead = 0;       // a dead supply never comes up
    wire q, load, ick, idq, rclkp, pen, e1, e5, eh, lock, rsg, oe, oen, go; reg [31:0] stat; reg [79:0] sent;
    // the supplies, each up 5 us after its switch, gone 5 us after
    wire #5000 u1 = e1; wire #5000 u5 = e5; wire #5000 uh = eh;
    wire l1 = (u1 && !dead[0]) || outside[0], l5 = (u5 && !dead[1]) || outside[1], lh = (uh && !dead[2]) || outside[2];
    // two 74HC165 in a chain: the wide header's register is the last
    reg [15:0] sr; always @(negedge load or posedge ick) if (!load) sr = {1'b0, ~wcode, 1'b0, ~fcode}; else sr = {sr[14:0], 1'b0};
    always @(fcode or wcode) if (!load) sr = {1'b0, ~wcode, 1'b0, ~fcode};
    assign #20 idq = sr[15];
    guard #(.BIAS(600), .RISE(900)) dut (clk, sck, mosi, ss, q, load, ick, idq, pwr, rails, pd, vls, vll, l1, !l5, !lh, flt, hvf && uh, ff, win, xarm, aclk, go, rsig,
        rclkp, pen, e1, e5, eh, lock, rsg, oe, oen);
    wire [3:0] wen, wsel, wlow; wire miso, txp, txn, alt; wire [7:0] ur, xui, qa, qb; wire [7:0] da, db;
    router r (fclk, oe, lock, go, 8'h00, 8'hff, ur, xui, da, qa, db, qb, 8'h00, wen, wsel, wlow, 4'h0, txp, txn, alt, sck, mosi, miso, fss);
    integer errors = 0, i, k; realtime off_out, off_sup; reg watching = 0, blip = 0; reg [7:0] copy [0:63]; reg [7:0] f1, f2;
    always @(negedge oe) off_out = $realtime; always @(negedge e1) off_sup = $realtime;
    always @(posedge oe or posedge e1 or posedge e5 or posedge eh) if (watching) blip = 1;
    task check(input ok, input [8*60:1] what); if (!ok) begin errors = errors + 1; $display("FAIL %0s at %0t", what, $time); end endtask
    task shift(input [79:0] w, input integer n); for (i = n - 1; i >= 0; i = i - 1) begin mosi = w[i]; #500 sck = 1; if (n - 1 - i < 32) stat[31 - (n - 1 - i)] = q; #500 sck = 0; end endtask
    task word(input [79:0] w, input integer n); begin ss = 0; #1000 shift(w, n); #1000 ss = 1; #1500; end endtask
    task status; word(80'h0, 8); endtask                                                       // 8 bits: read only, never a request
    // a whole request, with the serial number that the guard expects
    task request(input [7:0] e, input [1:0] mode, input [5:0] level, input [9:0] io, input [9:0] five, input [6:0] f, input [6:0] w, input [2:0] s);
        begin sent = {e, dut.last + 8'd1, mode, level, io, five, 4'h0, f, w, s, 7'h5A, 8'h01}; word(sent, 80); end endtask
    // the same from the codes and supplies: VCC_HV, or VCC_IO as the reference, or the target's own reference. 3.3 V, no target load
    task ask(input [6:0] f, input [6:0] w, input [2:0] s);
        request(w == 7'h20 ? 8'h7e : f == 7'h00 ? 8'h81 : f == 7'h38 ? 8'h40 : 8'h01, s[2] ? 2'd0 : s != 0 ? 2'd2 : 2'd1, s[2] ? 6'd0 : 6'd33, 0, 0, f, w, s); endtask
    task put(input [5:0] a, input [7:0] v); begin fss = 0; #600 shift({2'b10, a, v}, 16); #600 fss = 1; #600; copy[a] = v; end endtask
    task seal; begin f1 = 0; f2 = 0; for (k = 0; k < 62; k = k + 1) begin f1 = f1 + copy[k]; f2 = f2 + f1; end put(62, f1); put(63, f2); #10000; end endtask
    task arm; begin xarm = 1; #1000 aclk = 1; #2000 aclk = 0; #85000; end endtask                  // GO takes 32 to 64 us to name the entry
    task expect_(input [3:0] why, input [8*60:1] what); begin status; check({e1, e5, eh, oe} == 0 && pen, what); check(stat[31:29] == 5 && stat[28:25] == why, what); end endtask
    task grant; begin xarm = 0; if (!pen) ask(0, 0, 0); fcode = 7'h01; wcode = 0; #150000 ask(7'h01, 0, 3'b011); #300000 check(e1 && e5 && !eh && !pen && !oe, "granted"); end endtask
    task full; begin grant; arm; check(oe && !oen && lock, "armed"); end endtask
    initial begin
        check({e1, e5, eh, oe, rclkp} == 0 && pen && oen, "everything off at start");
        // the routing table must be complete first: the route of entry 01, UO0 to pin UO0, then the seal
        for (k = 0; k < 64; k = k + 1) copy[k] = (k >= 24 && k < 40) ? 8'h1f : 8'h00;
        #200000 grant; arm; check(!oe, "no outputs without the seal"); xarm = 0;
        put(8, 8'h40); put(23, 8'h01); put(62, 8'h60); put(63, 8'h00); #10000 check(!go, "a wrong seal is refused");
        seal; check(go, "sealed"); xarm = 1; #1000 aclk = 1; #2000 aclk = 0; #20000 check(lock && !oe, "no outputs before the entry is named"); #65000 check(oe, "outputs on"); check(qb[0], "the pin is driven");
        // nothing changes while they are on
        put(8, 8'h00); copy[8] = 8'h40; #5000 check(qb[0] && oe, "routing held"); rsig = 1; #2000 check(!rsg, "setting latches held"); rsig = 0; #2000;
        xarm = 0; #500 check(!oe, "the computer can always stop"); #10000 rsig = 1; #2000 check(rsg, "latches free again"); rsig = 0;
        // a write that overlaps the arming stops it, whichever comes first
        xarm = 1; fss = 0; #600 shift(16'h8000, 15); aclk = 1; #500 sck = 1; #500 sck = 0; #600 fss = 1; #90000 check(!oe, "no arming during a transfer"); aclk = 0;
        put(8, 8'h40); #10000; fss = 0; #600 mosi = 0; shift(16'h4420, 15);                   // all but the last bit of a write to address 8
        fss = 1; #10000 check(go, "an unfinished write changes nothing");
        xarm = 0; #20000;
        // the route must belong to the entry that was granted. Each of these tables has a correct seal
        put(8, 8'h80); seal; check(!go, "entry 01 with an open-drain pin"); put(8, 8'h60); seal; check(!go, "entry 01 inverted"); put(8, 8'h48); seal; check(!go, "entry 01 from another signal");
        put(8, 8'h40); put(9, 8'h41); seal; check(!go, "entry 01 with a second driver"); put(9, 8'h00); put(25, 8'h11); seal; check(!go, "entry 01 with a second input"); put(25, 8'h1f);
        put(8, 8'h00); put(25, 8'h11); seal; check(!go, "the route of entry 04 under number 01"); put(23, 8'h00); seal; check(!go, "a route without a number");
        grant; arm; check(!oe, "no outputs for a route without a number"); xarm = 0; #10000;
        put(23, 8'h04); seal; check(go, "the route of entry 04 under its own number");
        grant; arm; expect_(14, "a grant for entry 01 with the route of entry 04"); xarm = 0; #20000 arm; check(!oe, "needs a new request after a wrong route"); xarm = 0;
        put(25, 8'h1f); put(8, 8'h40); put(23, 8'h81); seal; check(go, "the same route on loose wires"); grant; arm; expect_(14, "a grant for the breakout with the number for loose wires"); xarm = 0;
        put(23, 8'h01); seal; grant; force go = 1; arm; expect_(14, "routing logic that names no entry"); release go; xarm = 0; #10000;
        // each fault: outputs off first, supplies after, and both stay off
        full; outside = 0; flt = 0; #10000 check(off_sup - off_out > 3000, "outputs before supplies"); expect_(9, "supply fault"); flt = 1;
        #200000 watching = 1; arm; #50000 check(!blip, "stays off until a new request"); watching = 0;
        full; fcode = 7'h03; #150000 expect_(3, "adapter changed"); fcode = 7'h01; #200000 watching = 1; arm; #50000 check(!blip, "the adapter is back, the grant is not"); word(sent, 80); #200000 expect_(12, "the old request again"); check(!blip, "a repeated word starts nothing"); watching = 0; full; fcode = 0; #150000 expect_(3, "adapter removed");
        full; pd = 0; #10000 expect_(7, "charger lost"); ask(7'h01, 0, 3'b001); #300000 check(e1 && !e5, "a fresh request without the charger"); ask(7'h01, 0, 0); pd = 1;
        full; ff = 0; #10000 expect_(10, "protector"); ff = 1;
        full; rails = 0; #10000 expect_(2, "protector supplies"); rails = 1;
        full; vls = 0; #10000 expect_(6, "pin supply too low for the switch"); vls = 1;
        full; dead = 1; #20000 expect_(8, "supply shorted"); dead = 0;
        full; pwr = 0; #200 check(!oe, "controller lost: outputs off without a clock"); #10000 pwr = 1; #2000 expect_(1, "controller lost");
        full; win = 0; #200 check(!oe, "reference lost"); #10000 win = 1; #20000 check(!oe, "needs a new arm"); arm; check(oe, "armed again"); xarm = 0;
        // requests that are refused
        ask(7'h01, 0, 0); #20000 status; check(stat[31:29] == 0 && !e1, "ended on request");
        outside = 1; ask(7'h01, 0, 3'b001); check(pen, "refused before the pin supply turns on"); #200000 expect_(5, "outside voltage on VCC_IO"); outside = 0;
        #20000 ask(7'h01, 0, 3'b011); #50000 outside = 2; #20000 expect_(5, "outside voltage during the wait"); outside = 0;
        #20000 ask(7'h02, 0, 3'b001); #200000 expect_(3, "another adapter than asked");
        ask(7'h01, 0, 3'b100); #200000 expect_(4, "VCC_HV without a wide adapter");
        fcode = 0; #150000 ask(0, 0, 3'b001); #200000 expect_(4, "no adapter, no supply"); ask(0, 0, 0); #300000 status; check(stat[31:29] == 3, "pins without an adapter are allowed");
        // RJ45 only: entry 58, with UO0 and UIO0 as in routes.py
        win = 0; put(8, 0); put(20, 8'h40); put(22, 8'h88); put(23, 8'h58); seal; ask(0, 0, 0); request(8'h58, 2'd1, 6'd33, 0, 0, 0, 0, 0); #300000;
        check(go && !alt && !txp && txn, "Ethernet route ready without ALT_REF");
        arm; check(!oe && oen && !lock, "no TX_EN latch output without a reference");
        win = 1; #20000 check(!oe, "valid reference still needs a fresh arm");
        arm; check(oe && !oen && !e1 && !e5 && !eh, "Ethernet with external VREF and no target supplies");
        xarm = 0; #10000;
        ask(0, 0, 0); wcode = 7'b0100000; fcode = 7'h00; pd = 0; #150000 ask(0, 7'b0100000, 3'b100); #200000 expect_(7, "VCC_HV without the charger");
        pd = 1; request(8'h7e, 2'd0, 0, 0, 0, 0, 7'h20, 3'b101); #200000 expect_(4, "VCC_HV and VCC_IO together"); ask(0, 7'b0100000, 3'b100); #300000 check(eh && !e1 && !e5, "VCC_HV with charger and adapter"); hvf = 0; #10000 expect_(9, "VCC_HV fault"); hvf = 1; #200000; ask(0, 0, 0); wcode = 0;
        fcode = 7'b0111000; #150000 vll = 0; ask(7'b0111000, 0, 3'b001); #200000 expect_(6, "5 V refused for a 3.3 V adapter"); vll = 1; ask(7'b0111000, 0, 3'b001); #300000 check(e1, "3.3 V allowed"); ask(0, 0, 0);
        // damaged words
        fcode = 1; #150000 sent = {8'h01, dut.last + 8'd1, 2'd2, 6'd33, 10'd0, 10'd0, 4'h0, 7'h01, 7'h00, 3'b001, 7'h5A, 8'h01};
        word(sent ^ 80'h100, 80); #200000 check(!e1 && pen, "wrong key"); word(sent >> 1, 79); #200000 check(!e1 && pen, "too short"); word(sent, 81); #200000 check(!e1 && pen, "too long");
        word(sent[31:0], 32); #200000 check(!e1 && pen, "the old 32-bit word"); word(sent, 80); #300000 check(e1, "the same word undamaged");
        if (errors == 0) $display("PASS"); $finish;
    end
endmodule
