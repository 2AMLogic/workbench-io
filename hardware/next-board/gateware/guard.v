// The next board's guard: the only logic that can switch on a target supply or an output. For an iCE40UP5K-SG48 with its
// own flash, which the I/O controller cannot reach. Simulated only: see gateware/test_guard.v.
//
// The I/O controller asks for a grant with one 80-bit word, MSB first, while ss_n is low:
//   {entry [7:0], serial [7:0], mode [1:0], level [5:0], target load on VCC_IO [9:0], on 5V_SW [9:0], 4'h0,
//    fast adapter code [6:0], wide adapter code [6:0], VCC_HV, 5V_SW, VCC_IO, 7'h5A, supply settings [7:0]}
// The entry is one adapter with one exact program, from grants.vh, which grants.py writes. It fixes the adapter codes, the modes,
// the supplies, the levels (0.1 V) and the adapter's own load (mA). Rules: docs/grants.md. A code has a 1 for each grounded contact.
// The serial number must be one more than that of the last request, so a repeated word is no fresh request.
// The word only counts when it has exactly 80 bits and the key 5A. While a grant is on, any word ends it. Nothing in a grant can
// be changed. Status comes back during the same transfer, in the first 32 bits:
//   {state [2:0], reason [3:0], fast code found [6:0], wide code found [6:0], VCC_IO live, 5V_SW live, VCC_HV live, last serial [7:0]}
//
// Order of a grant: settings latched -> pin supply on, requested contacts watched for an outside voltage -> supplies on ->
// supplies present -> outputs may be armed -> the routing logic names its entry -> outputs on. Any fault: outputs off at once,
// supplies off 2 us later, then a new word is needed.
`default_nettype none
module guard #(
    parameter BIAS = 120_000, RISE = 300_000, HOLD = 12, FILTER = 8      // 20 ms, 50 ms, 2 us and 1.3 us at 6 MHz
) (
    input  wire clk,
    input  wire s_sck, input wire s_mosi, input wire ss_n, output wire guard_q,          // from the I/O controller
    output reg  id_load_n, output reg id_ck, input wire id_q,                            // the adapter's contacts, scanned here
    input  wire pwr_ok,                                                                  // computer side, I/O supervisor and I/O controller all well
    input  wire rails_ok, input wire pd_ok, input wire vl_source_ok, input wire vl_low_ok,
    input  wire vccio_live, input wire v5sw_live_n, input wire hv_live_n,
    input  wire sup_flt_n, input wire hv_flt_n,                                          // the VCC_HV switch also reports a fault while it is off
    input  wire ff_n, input wire window_ok,
    input  wire x_arm, input wire x_arm_clk, input wire go, input wire rclk_sig,
    output reg  pwr_rclk, output reg pwr_en_n, output wire vccio_en, output wire v5sw_en, output wire hv_en,
    output reg  lock, output reg rclk_sig_g, output wire out_en, output wire out_en_n
);
    localparam IDLE = 3'd0, BIASED = 3'd1, RISING = 3'd2, ON = 3'd3, RELEASE = 3'd4, FAULT = 3'd5;
    // Reasons, kept until the next grant
    localparam NONE = 0, LOST = 1, RAIL = 2, IDENT = 3, REFUSED = 4, CONTACT = 5, VOLTS = 6, CHARGER = 7, ABSENT = 8, SUPPLY = 9, PROTECT = 10, ASKED = 11, STALE = 12, BUDGET = 13, ROUTE = 14;
    reg [2:0] state = IDLE; reg [3:0] reason = NONE;
    reg [18:0] timer = 0;

    reg [2:0] want = 0;                                                                  // the supplies granted: VCC_HV, 5V_SW, VCC_IO

    // --- inputs, two stages each
    wire [18:0] raw = {hv_flt_n, s_sck, s_mosi, ss_n, id_q, pwr_ok, rails_ok, pd_ok, vl_source_ok, vl_low_ok, vccio_live, v5sw_live_n, hv_live_n, sup_flt_n, ff_n, x_arm_clk, go, rclk_sig, window_ok};
    reg [18:0] s0 = 0, s1 = 0;
    always @(posedge clk) begin s0 <= raw; s1 <= s0; end
    wire sck = s1[17], mosi = s1[16], ss = s1[15], idq = s1[14], pwr = s1[13], rails = s1[12], pd = s1[11], vl_src = s1[10], vl_low = s1[9];
    wire [2:0] live = {!s1[6], !s1[7], s1[8]};                                           // VCC_HV, 5V_SW, VCC_IO
    wire flt_n = s1[5] && (s1[18] || !want[2]), prot_n = s1[4], arm_clk = s1[3], router_go = s1[2], rclk = s1[1], window = s1[0];

    // --- adapter contacts: two chained 74HC165, read all the time. A reading counts once it has come twice
    reg [6:0] scan = 0; reg [15:0] bits = 0, found = 16'hffff, solid = 16'hffff; reg [1:0] same = 0;
    wire [4:0] step = scan[6:2];
    wire [6:0] fid = ~solid[6:0], wid = ~solid[14:8];
    wire known = same == 2'd3 && !solid[15] && !solid[7];                               // both spare inputs are grounded
    initial begin id_load_n = 1; id_ck = 0; end
    always @(posedge clk) begin
        scan <= scan + 7'd1;
        id_load_n <= step != 5'd0;
        id_ck <= step >= 5'd1 && step <= 5'd16 && scan[1];
        if (step >= 5'd1 && step <= 5'd16 && scan[1:0] == 2'd1) bits <= {bits[14:0], idq};
        if (scan == 7'd127) begin
            found <= bits;
            if (bits == found) begin solid <= bits; if (same != 2'd3) same <= same + 2'd1; end else same <= 2'd0;
        end
    end

    // --- what each entry may be given, written by grants.py
    `include "grants.vh"

    // --- the word
    reg [79:0] word = 0; reg [31:0] back = 0; reg [6:0] count = 0; reg [7:0] last = 0; reg sck1 = 0, ss1 = 1; reg commit = 0;
    assign guard_q = back[31];
    always @(posedge clk) begin
        sck1 <= sck; ss1 <= ss; commit <= 0;
        if (ss1 && !ss) begin count <= 0; back <= {state, reason, fid, wid, live[0], live[1], live[2], last}; end
        else if (!ss && sck && !sck1) begin word <= {word[78:0], mosi}; if (count != 7'd127) count <= count + 7'd1; end
        else if (!ss && !sck && sck1) back <= {back[30:0], 1'b0};
        if (ss && !ss1) commit <= count == 7'd80 && word[14:8] == 7'h5A;
    end
    reg [6:0] want_f = 0, want_w = 0; reg [7:0] who = 0; reg charger = 0, low_only = 0;
    wire [7:0] r_who = word[79:72], r_serial = word[71:64]; wire [1:0] r_mode = word[63:62]; wire [5:0] r_level = word[61:56];
    wire [11:0] r_io = word[55:46], r_5v = word[45:36];                                            // mA, for the target alone
    wire [6:0] r_f = word[31:25], r_w = word[24:18]; wire [2:0] r_s = word[17:15];

    // --- is it allowed? HOUSE: the board supplies VCC_IO, which is then the reference. Every other mode keeps the fast supplies off
    localparam HV = 2'd0, TARGET = 2'd1, HOUSE = 2'd2, MARK = 2'd3;
    wire e_valid, e_may5, e_need5, e_feed5, e_feedio, e_low; wire [6:0] e_f, e_w; wire [3:0] e_modes; wire [5:0] e_blo, e_bhi, e_elo, e_ehi; wire [7:0] e_io, e_5v;
    assign {e_valid, e_f, e_w, e_modes, e_may5, e_need5, e_feed5, e_feedio, e_low, e_blo, e_bhi, e_elo, e_ehi, e_io, e_5v} = grant_of(r_who);
    wire seen_ok = known && fid == r_f && wid == r_w;
    wire named = e_valid && e_f == r_f && e_w == r_w && word[35:32] == 0 && e_modes[r_mode];
    wire switched = r_mode == HOUSE ? r_s[0] && !r_s[2] && (!r_s[1] || e_may5) && (r_s[1] || !e_need5) :
                    r_mode == HV ? r_s == 3'b100 : r_s == 3'b000;
    wire level_ok = r_mode == HOUSE ? r_level >= e_blo && r_level <= e_bhi : r_mode == TARGET ? r_level >= e_elo && r_level <= e_ehi : r_level == 0;
    wire [11:0] n_io = r_io + e_io, n_5v = r_s[1] ? r_5v + e_5v : 12'd0;
    wire [11:0] n_usb = (n_io == 0 ? 12'd0 : n_io + (n_io >> 3) + (n_io >> 6) + 12'd2) + n_5v;    // from 5V_IO, never below n_io / 0.88 + n_5v
    wire load_ok = r_mode != HOUSE ? r_io == 0 && r_5v == 0 :
                   (e_feedio || r_io == 0) && ((r_s[1] && e_feed5) || r_5v == 0) && n_io <= IO_MAX && n_5v <= V5_MAX && n_io + n_5v <= SHARED_MAX && (pd || n_usb <= USB_MAX);
    wire [7:0] next = last + 8'd1;
    wire [3:0] answer = !pwr ? LOST : !rails ? RAIL : r_serial != next ? STALE : !seen_ok ? IDENT : !named || !switched ? REFUSED :
                        !level_ok ? VOLTS : (r_s[2] && !pd) ? CHARGER : !load_ok ? BUDGET : !prot_n ? PROTECT : (r_s & live) != 0 ? CONTACT : NONE;

    // --- faults during a grant. Each must last FILTER clocks
    reg [3:0] n_flt = 0;
    wire started = state == ON;
    // Each scan of the contacts is compared with the grant, also one that differs from the scan before it. Two bad ones in four end it
    reg [3:0] odd = 0; reg wrong = 0;
    wire moved = (odd[0] && |odd[3:1]) || (odd[1] && |odd[3:2]) || (odd[2] && odd[3]);
    wire [3:0] seen = !pwr ? LOST : !rails ? RAIL : (fid != want_f || wid != want_w || moved) ? IDENT : wrong ? ROUTE : (charger && !pd) ? CHARGER :
                      !prot_n ? PROTECT : (state != BIASED && ((want[0] && !vl_src) || (low_only && !vl_low))) ? VOLTS :
                      (started && !flt_n) ? SUPPLY : (started && (want & ~live) != 0) ? ABSENT : NONE;
    wire active = state == BIASED || state == RISING || state == ON;
    wire fault = n_flt == FILTER;

    reg [2:0] on = 0;
    assign {hv_en, v5sw_en, vccio_en} = on;
    initial begin pwr_rclk = 0; pwr_en_n = 1; lock = 0; rclk_sig_g = 0; end
    always @(posedge clk) begin
        pwr_rclk <= 0;
        n_flt <= (!active || seen == NONE) ? 4'd0 : fault ? n_flt : n_flt + 4'd1;
        timer <= timer + 19'd1;
        if (!active) odd <= 0; else if (scan == 7'd127) odd <= {odd[2:0], bits != {1'b0, ~want_w, 1'b0, ~want_f}};
        case (state)
            IDLE, FAULT: begin
                on <= 0; pwr_en_n <= 1;
                if (commit) begin
                    want_f <= r_f; want_w <= r_w; want <= r_s; who <= r_who; charger <= pd; low_only <= e_low; timer <= 0;
                    if (r_serial == next) last <= next;                                  // used up, also by a request that is refused
                    reason <= answer; state <= answer == NONE ? BIASED : FAULT;
                    pwr_rclk <= 1;                                                       // the supply settings follow the word, and are held from here
                end
            end
            BIASED: begin
                pwr_en_n <= 0;
                if (fault) begin reason <= seen; state <= RELEASE; timer <= 0; end
                else if (commit) begin reason <= ASKED; state <= RELEASE; timer <= 0; end
                else if ((want & live) != 0) begin reason <= CONTACT; state <= RELEASE; timer <= 0; end
                else if (timer == BIAS) begin
                    timer <= 0;
                    if ((want[0] && !vl_src) || (low_only && !vl_low)) begin reason <= VOLTS; state <= RELEASE; end
                    else begin on <= want; state <= RISING; end
                end
            end
            RISING: begin
                if (fault) begin reason <= seen; state <= RELEASE; timer <= 0; end
                else if (commit) begin reason <= ASKED; state <= RELEASE; timer <= 0; end
                else if (timer == RISE) state <= ON;
            end
            ON: if (fault || commit) begin reason <= fault ? seen : ASKED; state <= RELEASE; timer <= 0; end
            RELEASE: if (timer == HOLD) state <= reason == ASKED ? IDLE : FAULT;          // outputs are off already, the supplies follow
            default: state <= FAULT;
        endcase
    end

    // --- outputs. LOCK stops the routing logic and the setting latches first. Then GO names the entry, and then the outputs turn on
    reg arm1 = 1, drive = 0; reg [4:0] wait_ = 0;
    reg reading = 0, go1 = 1; reg [15:0] name = 0; reg [4:0] got = 0; reg [5:0] span = 0;     // clocks since GO last changed
    wire ready = state == ON && seen == NONE && window;
    wire well = ready && router_go;
    always @(posedge clk) begin
        arm1 <= arm_clk; go1 <= router_go;
        if (state != ON) wrong <= 0;
        if (!drive && !lock) begin
            wait_ <= 0; reading <= 0; name <= 0; got <= 0; span <= 0;
            if (arm_clk && !arm1 && x_arm && well) begin lock <= 1; reading <= 1; end
        end else if (reading && ready && x_arm) begin                                   // a low of 11 clocks or more is a 1
            span <= router_go != go1 ? 6'd1 : span + 6'd1;
            if (router_go && !go1) begin name <= {name[14:0], span >= 6'd11}; if (got != 5'd31) got <= got + 5'd1; end
            else if (router_go && got == 5'd16 && span == 6'd20) begin reading <= 0; wrong <= name != {POLICY, who}; end
            else if (span == 6'd40) begin reading <= 0; wait_ <= 0; wrong <= 1; end      // it never named one
        end else if (reading || !(well && x_arm)) begin                                 // off. LOCK stays a little longer than the outputs
            reading <= 0;
            if (drive) wait_ <= 0; else wait_ <= wait_ + 5'd1;
            drive <= 0;
            if (!drive && wait_[3]) lock <= 0;
        end else if (!drive) begin
            wait_ <= wait_ == 5'd31 ? wait_ : wait_ + 5'd1;
            if (wait_ == 5'd24) drive <= 1;                                               // 4 us: 64 clocks of the routing logic
        end
        rclk_sig_g <= rclk && !lock;
    end
    // These reach the outputs without waiting for a clock
    assign out_en = drive && pwr_ok && window_ok && go && x_arm;
    assign out_en_n = !out_en;
endmodule
