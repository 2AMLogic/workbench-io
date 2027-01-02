// Routing logic of the next board, for an iCE40HX4K-TQ144. Simulated only: see gateware/test_router.v.
//
// Data paths are combinational: isolator -> one mux -> pin cell, and back. A 64-byte settings table is written over SPI
// while LOCK is low and cannot change while it is high. Every pin is off until it has been set.
//
// GO tells the guard (guard.v) that the outputs may turn on: the settings are complete, no transfer is running and no wide
// pin has a fault. The last step of every change is the seal, a checksum of the whole table. GO drops
// at every write and comes back only if the table still matches the seal.
//
// The table also has to be the route of one grant entry, byte for byte: address 23 names the entry and routes.vh, written by
// grants.py, holds the route. When LOCK rises, GO sends 16 bits, MSB first: {POLICY, entry}. Each bit is a low pulse, 1 us for
// a 0 and 3 us for a 1, with 1 us high after it. The guard turns no output on unless that is the entry it granted.
//
//   address 0-7    UIO pin    {mode[1:0], invert, source[4:0]}      mode 0 off, 1 push-pull, 2 open drain
//           8-15   UO pin     the same
//          16-19   W pin      {mode[1:0], invert, source[4:0]}      mode 0 off, 1 high/low, 2 pull low only
//          20      10BASE-T   {2'b enable, 1'b0, source[4:0]}
//          21      reference  {7'b0, allow an RS-232 level on W1 to stand in for the reference voltage}
//          22      10BASE-T   {1, 2'b0, source[4:0]} gives the second half its own source
//          23      entry      number of the grant entry that this table is for
//          24-31   to UI n    {2'b0, invert, source[4:0]}
//          32-39   to UIO n   the same
//          40-47   UIO pin n  {on, invert, 1'b0, source[4:0]}        a second emulator signal that must be 1 for the pin to drive
//          48-55   UO pin n   the same
//          62, 63  seal       Fletcher checksum of 0-61, {sum, sum of sums}
//
// A pin that is driving sends a 1 back to the emulator, whatever the invert bit says: the shifter cannot drive and listen at once.
//
// Source towards a pin: 0-7 emulator UO, 8-15 emulator UIO, 31 constant 0.
// Source towards the emulator: 0-7 UIO pins, 8-15 UO pins, 16-23 UI pins, 24-27 W pins, 31 constant 1.
// SPI mode 0, two bytes: {write, 1'b0, address[5:0]}, data. The stored byte comes back in the second byte.
`default_nettype none
module router (
    input  wire fpga_clk, input wire out_en, input wire lock, output wire go,
    input  wire [7:0] x_uo, input wire [7:0] x_us, output wire [7:0] x_ur, output wire [7:0] x_ui,
    inout  wire [7:0] d_uio, output wire [7:0] q_uio,
    inout  wire [7:0] d_uo, output wire [7:0] q_uo,
    input  wire [7:0] d_ui,
    output wire [3:0] wd_en_q, output wire [3:0] wd_sel, output wire [3:0] wl_on_q, input wire [3:0] w_rd,
    output wire txp, output wire txn, output reg alt_ref,
    input  wire s_sck, input wire s_mosi, output wire s_miso, input wire fpga_ss
);
    parameter SHORT_CLOCKS = 320;       // 20 us at 16 MHz: longer than any wide-pin edge, short enough for the 330 ohm resistor
    parameter MARK_CLOCKS = 4096;       // 256 us of RS-232 idle level before it counts as a reference
    parameter SPACE_CLOCKS = 640_000;   // 40 ms: longer than any character at 300 baud and up. A longer gap means unplugged
    `include "routes.vh"
    integer i, j;
    reg [7:0] set [0:63];
    initial for (j = 0; j < 64; j = j + 1) set[j] = (j >= 24 && j < 40) ? 8'h1f : 8'h00;

    // --- settings over SPI, sampled by the 16 MHz clock. Keep SCK at or below 2 MHz
    reg [2:0] sck = 0, ss = 3'b111; reg [1:0] mosi = 0, held = 2'b11;
    reg [3:0] count = 0; reg [7:0] sh = 0, cmd = 0, back = 0;
    wire rise = sck[2:1] == 2'b01, fall = sck[2:1] == 2'b10;
    assign s_miso = fpga_ss ? 1'bz : back[7];
    always @(posedge fpga_clk) begin
        sck <= {sck[1:0], s_sck}; ss <= {ss[1:0], fpga_ss}; mosi <= {mosi[0], s_mosi}; held <= {held[0], lock || out_en};
        if (ss[1]) count <= 0;
        else if (rise) begin
            sh <= {sh[6:0], mosi[1]};
            count <= count + 4'd1;
            if (count == 4'd7) cmd <= {sh[6:0], mosi[1]};
            if (count == 4'd15 && cmd[7] && !held[1]) set[cmd[5:0]] <= {sh[6:0], mosi[1]};
        end else if (fall) back <= (count == 4'd8) ? set[cmd[5:0]] : {back[6:0], 1'b0};
    end

    // --- the seal: add up the table again and again. A write starts the sum over
    reg [5:0] at = 0; reg [7:0] s1 = 0, s2 = 0; reg sealed = 0, fits = 1; reg [2:0] quiet = 0;
    wire [7:0] n1 = s1 + set[at];
    wire write = !ss[1] && rise && count == 4'd15 && cmd[7];
    always @(posedge fpga_clk) begin
        quiet <= (!ss[1] || !ss[0]) ? 3'd0 : quiet == 3'd7 ? 3'd7 : quiet + 3'd1;
        if (write && !held[1]) begin at <= 0; s1 <= 0; s2 <= 0; sealed <= 0; fits <= 1; end
        else if (at == 6'd62) begin at <= 0; s1 <= 0; s2 <= 0; fits <= 1; sealed <= s1 == set[62] && s2 == set[63] && (s1 | s2) != 0 && fits; end
        else begin at <= at + 6'd1; s1 <= n1; s2 <= s2 + n1; fits <= fits && route_ok(set[23], at, set[at]); end
    end
    reg trip = 1;
    reg low = 0;                                                    // a low pulse of the entry number
    assign go = sealed && !trip && !low && (quiet == 3'd7 || held[1]);      // reading is allowed while the outputs are on

    // --- which entry this is, sent once after LOCK rises. The table cannot change from then on
    reg held1 = 0; reg [15:0] name = 0; reg [4:0] left = 0; reg [6:0] tick = 0;
    wire [6:0] long_ = name[15] ? 7'd48 : 7'd16;
    always @(posedge fpga_clk) begin
        held1 <= held[1]; low <= 0;
        if (!held[1]) left <= 0;
        else if (!held1) begin name <= {POLICY, set[23]}; left <= 5'd16; tick <= 0; end
        else if (left != 0) begin
            low <= tick < long_;
            if (tick == long_ + 7'd15) begin tick <= 0; name <= {name[14:0], 1'b0}; left <= left - 5'd1; end
            else tick <= tick + 7'd1;
        end
    end

    // --- towards the pins
    wire [31:0] from_emu = {16'h0000, x_us, x_uo};
    wire [31:0] to_emu, driven;
    assign driven[31:16] = 16'h0000;
    genvar g;
    generate
        for (g = 0; g < 8; g = g + 1) begin : pins
            wire [7:0] a = set[g], b = set[8 + g];
            wire va = from_emu[a[4:0]] ^ a[5], vb = from_emu[b[4:0]] ^ b[5];
            wire [7:0] ea = set[40 + g], eb = set[48 + g];
            wire on_a = !ea[7] || (from_emu[ea[4:0]] ^ ea[6]), on_b = !eb[7] || (from_emu[eb[4:0]] ^ eb[6]);
            // Open drain: drive only a low. The shifter turns round, so the same wire then reads the contact
            assign q_uio[g] = on_a && (a[7:6] == 2'd1 || (a[7:6] == 2'd2 && !va));
            assign q_uo[g]  = on_b && (b[7:6] == 2'd1 || (b[7:6] == 2'd2 && !vb));
            // The gates outside need OUT_EN too. Without it the shifters listen, so these outputs must let go
            assign d_uio[g] = (q_uio[g] && out_en) ? va : 1'bz;
            assign d_uo[g]  = (q_uo[g] && out_en) ? vb : 1'bz;
            assign driven[g] = q_uio[g] && out_en;
            assign to_emu[g] = d_uio[g];
            assign driven[8 + g] = q_uo[g] && out_en;
            assign to_emu[8 + g] = d_uo[g];
            assign to_emu[16 + g] = d_ui[g];
            wire [7:0] c = set[24 + g], e = set[32 + g];
            assign x_ui[g] = driven[c[4:0]] || (to_emu[c[4:0]] ^ c[5]);
            assign x_ur[g] = driven[e[4:0]] || (to_emu[e[4:0]] ^ e[5]);
        end
    endgenerate
    assign to_emu[31:28] = 4'hf;

    // --- wide pins, with a trip when a driven pin does not follow. Each pin has a fault budget: a clock of disagreement costs
    // 3, a clock of agreement gives back 1. So a fault for more than a quarter of the time always trips, and heat stays bounded
    // however the fault and the signal are pulsed. Turning the outputs off does not refill the budget
    reg [1:0] oe = 0; reg [3:0] rd0 = 0, rd1 = 0; reg [11:0] late [0:3];
    initial begin for (j = 0; j < 4; j = j + 1) late[j] = 0; alt_ref = 1'b0; end
    wire [3:0] want, check;
    generate
        for (g = 0; g < 4; g = g + 1) begin : wides
            wire [7:0] a = set[16 + g];
            wire v = from_emu[a[4:0]] ^ a[5];
            assign wd_en_q[g] = a[7:6] == 2'd1;
            assign wd_sel[g]  = v;
            assign wl_on_q[g] = a[7:6] == 2'd2 && !v;
            assign want[g]  = v;
            assign check[g] = wd_en_q[g] || wl_on_q[g];
            assign to_emu[24 + g] = w_rd[g];
        end
    endgenerate
    wire tx = from_emu[set[20][4:0]];
    assign txp = set[20][7:6] == 2'd1 && tx;
    // The second program of the pair drives the other half, so both can rest low between frames. Without it: the opposite
    wire tx2 = set[22][7] ? from_emu[set[22][4:0]] : !tx;
    assign txn = set[20][7:6] == 2'd1 && tx2;

    reg [3:0] bad, warm;
    always @(posedge fpga_clk) begin
        rd0 <= w_rd; rd1 <= rd0; oe <= {oe[0], out_en};
        for (i = 0; i < 4; i = i + 1) begin
            if (oe[1] && check[i] && rd1[i] != want[i]) late[i] <= late[i] > 3 * SHORT_CLOCKS - 3 ? 3 * SHORT_CLOCKS : late[i] + 12'd3;
            else if (late[i] != 0) late[i] <= late[i] - 12'd1;
            bad[i] = late[i] >= 3 * SHORT_CLOCKS - 2; warm[i] = late[i] != 0;
        end
        // A trip clears only once the outputs are off and the budget is full again
        trip <= |bad || (trip && (held[1] || |warm));
    end
    // RS-232 idles negative. With the receive threshold at -1.5 V a mark reads low, and a space or an unplugged cable reads high.
    // Enough idle qualifies the sender. After that characters may pass, and only a high longer than any character ends it
    reg [12:0] mark = 0; reg [19:0] space = 0;
    always @(posedge fpga_clk) begin
        mark  <= rd1[1] ? 13'd0 : mark == MARK_CLOCKS ? mark : mark + 13'd1;
        space <= !rd1[1] ? 20'd0 : space == SPACE_CLOCKS ? space : space + 20'd1;
        if (!set[21][0] || space == SPACE_CLOCKS) alt_ref <= 0;
        else if (mark == MARK_CLOCKS) alt_ref <= 1;
    end
endmodule
