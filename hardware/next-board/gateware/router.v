// Routing logic of the next board, for an iCE40HX4K-TQ144. Simulated only: see gateware/test_router.v.
//
// Data paths are combinational: isolator -> one mux -> pin cell, and back. A 64-byte settings table is written over SPI
// while OUT_EN is low and cannot change while it is high. Every pin is off until it has been set.
//
//   address 0-7    UIO pin    {mode[1:0], invert, source[4:0]}      mode 0 off, 1 push-pull, 2 open drain
//           8-15   UO pin     the same
//          16-19   W pin      {mode[1:0], invert, source[4:0]}      mode 0 off, 1 high/low, 2 pull low only
//          20      10BASE-T   {2'b enable, 1'b0, source[4:0]}
//          21      reference  {7'b0, allow an RS-232 level on W1 to stand in for the reference voltage}
//          24-31   to UI n    {2'b0, invert, source[4:0]}
//          32-39   to UIO n   the same. Sends nothing back while the same-numbered pin drives push-pull
//
// Source towards a pin: 0-7 emulator UO, 8-15 emulator UIO, 31 constant 0.
// Source towards the emulator: 0-7 UIO pins, 8-15 UO pins, 16-23 UI pins, 24-27 W pins, 31 constant 1.
// SPI mode 0, two bytes: {write, 1'b0, address[5:0]}, data. The stored byte comes back in the second byte.
`default_nettype none
module router (
    input  wire fpga_clk, input wire out_en,
    input  wire [7:0] x_uo, input wire [7:0] x_us, output wire [7:0] x_ur, output wire [7:0] x_ui,
    inout  wire [7:0] d_uio, output wire [7:0] q_uio,
    inout  wire [7:0] d_uo, output wire [7:0] q_uo,
    input  wire [7:0] d_ui,
    output wire [3:0] wd_en_q, output wire [3:0] wd_sel, output wire [3:0] wl_on_q, input wire [3:0] w_rd,
    output wire txp, output wire txn, output reg trip, output reg alt_ref,
    input  wire s_sck, input wire s_mosi, output wire s_miso, input wire fpga_ss
);
    parameter SHORT_CLOCKS = 320;       // 20 us at 16 MHz: longer than any wide-pin edge, short enough for the 330 ohm resistor
    integer i, j;
    reg [7:0] set [0:63];
    initial for (j = 0; j < 64; j = j + 1) set[j] = (j >= 24 && j < 40) ? 8'h1f : 8'h00;

    // --- settings over SPI, sampled by the 16 MHz clock. Keep SCK at or below 2 MHz
    reg [2:0] sck = 0, ss = 3'b111; reg [1:0] mosi = 0, lock = 2'b11;
    reg [3:0] count = 0; reg [7:0] sh = 0, cmd = 0, back = 0;
    wire rise = sck[2:1] == 2'b01, fall = sck[2:1] == 2'b10;
    assign s_miso = fpga_ss ? 1'bz : back[7];
    always @(posedge fpga_clk) begin
        sck <= {sck[1:0], s_sck}; ss <= {ss[1:0], fpga_ss}; mosi <= {mosi[0], s_mosi}; lock <= {lock[0], out_en};
        if (ss[1]) count <= 0;
        else if (rise) begin
            sh <= {sh[6:0], mosi[1]};
            count <= count + 4'd1;
            if (count == 4'd7) cmd <= {sh[6:0], mosi[1]};
            if (count == 4'd15 && cmd[7] && !lock[1]) set[cmd[5:0]] <= {sh[6:0], mosi[1]};
        end else if (fall) back <= (count == 4'd8) ? set[cmd[5:0]] : {back[6:0], 1'b0};
    end

    // --- towards the pins
    wire [31:0] from_emu = {16'h0000, x_us, x_uo};
    wire [31:0] to_emu;
    genvar g;
    generate
        for (g = 0; g < 8; g = g + 1) begin : pins
            wire [7:0] a = set[g], b = set[8 + g];
            wire va = from_emu[a[4:0]] ^ a[5], vb = from_emu[b[4:0]] ^ b[5];
            // Open drain: drive only a low. The shifter turns round, so the same wire then reads the contact
            assign q_uio[g] = a[7:6] == 2'd1 || (a[7:6] == 2'd2 && !va);
            assign q_uo[g]  = b[7:6] == 2'd1 || (b[7:6] == 2'd2 && !vb);
            // The gates outside need OUT_EN too. Without it the shifters listen, so these outputs must let go
            assign d_uio[g] = (q_uio[g] && out_en) ? va : 1'bz;
            assign d_uo[g]  = (q_uo[g] && out_en) ? vb : 1'bz;
            assign to_emu[g] = (q_uio[g] && out_en) ? 1'b1 : d_uio[g];
            assign to_emu[8 + g] = (q_uo[g] && out_en) ? 1'b1 : d_uo[g];
            assign to_emu[16 + g] = d_ui[g];
            wire [7:0] c = set[24 + g], e = set[32 + g];
            assign x_ui[g] = to_emu[c[4:0]] ^ c[5];
            assign x_ur[g] = (a[7:6] == 2'd1) || (to_emu[e[4:0]] ^ e[5]);
        end
    endgenerate
    assign to_emu[31:28] = 4'hf;

    // --- wide pins, with a trip when a driven pin does not follow
    reg [3:0] rd0 = 0, rd1 = 0; reg [8:0] late [0:3];
    initial begin for (j = 0; j < 4; j = j + 1) late[j] = 0; trip = 1'b1; alt_ref = 1'b0; end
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
    assign txn = set[20][7:6] == 2'd1 && !tx;

    reg [3:0] bad;
    reg [11:0] alt_count = 0;
    always @(posedge fpga_clk) begin
        rd0 <= w_rd; rd1 <= rd0;
        for (i = 0; i < 4; i = i + 1) begin
            if (!lock[1] || !check[i] || rd1[i] == want[i]) late[i] <= 0;
            else if (late[i] != SHORT_CLOCKS) late[i] <= late[i] + 9'd1;
            bad[i] = late[i] == SHORT_CLOCKS;
        end
        // A trip clears only once the lock-out has switched the outputs off
        trip <= |bad || (trip && lock[1]);
        // RS-232 idles negative: a steady low on W1 shows a powered sender. Counted, so noise cannot pass
        alt_ref <= set[21][0] && alt_count == 12'hfff;
    end
    always @(posedge fpga_clk) alt_count <= rd1[1] ? 12'd0 : alt_count + {11'd0, alt_count != 12'hfff};
endmodule
