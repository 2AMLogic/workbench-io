// The next board's guard: the only logic that can switch on a target supply or an output. For an iCE40UP5K-SG48 with its
// own flash, which the I/O controller cannot reach. Simulated only: see gateware/test_guard.v.
//
// The I/O controller asks for a grant with one 32-bit word, MSB first, while ss_n is low:
//   {fast adapter code [6:0], wide adapter code [6:0], VCC_HV, 5V_SW, VCC_IO, 7'h5A, supply settings [7:0]}
// A code has a 1 for each grounded contact. The word only counts when it has exactly 32 bits and the key 5A. While a grant
// is on, any word ends it. Nothing in a grant can be changed. Status comes back during the same transfer:
//   {state [2:0], reason [3:0], fast code found [6:0], wide code found [6:0], VCC_IO live, 5V_SW live, VCC_HV live, 8'h00}
//
// Order of a grant: settings latched -> pin supply on, requested contacts watched for an outside voltage -> supplies on ->
// supplies present -> outputs may be armed. Any fault: outputs off at once, supplies off 2 us later, then a new word is needed.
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
    localparam NONE = 0, LOST = 1, RAIL = 2, IDENT = 3, REFUSED = 4, CONTACT = 5, VOLTS = 6, CHARGER = 7, ABSENT = 8, SUPPLY = 9, PROTECT = 10, ASKED = 11;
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

    // --- what each adapter may be given, written from adapters.csv
    `include "adapters.vh"

    // --- the word
    reg [31:0] word = 0, back = 0; reg [5:0] count = 0; reg sck1 = 0, ss1 = 1; reg commit = 0;
    assign guard_q = back[31];
    always @(posedge clk) begin
        sck1 <= sck; ss1 <= ss; commit <= 0;
        if (ss1 && !ss) begin count <= 0; back <= {state, reason, fid, wid, live[0], live[1], live[2], 8'h00}; end
        else if (!ss && sck && !sck1) begin word <= {word[30:0], mosi}; if (count != 6'd63) count <= count + 6'd1; end
        else if (!ss && !sck && sck1) back <= {back[30:0], 1'b0};
        if (ss && !ss1) commit <= count == 6'd32 && word[14:8] == 7'h5A;
    end
    reg [6:0] want_f = 0, want_w = 0; reg charger = 0;
    wire [4:0] may_f = allowed_fast(word[31:25]), may_w = allowed_wide(word[24:18]);               // {known, 3.3 V only, VCC_HV, 5V_SW, VCC_IO}
    wire stranger = !may_f[4] || !may_w[4];                                                        // a code that no adapter has, as with one bad contact
    reg low_only = 0;

    // --- faults during a grant. Each must last FILTER clocks
    reg [3:0] n_flt = 0;
    wire started = state == ON;
    wire [3:0] seen = !pwr ? LOST : !rails ? RAIL : (fid != want_f || wid != want_w) ? IDENT : (charger && !pd) ? CHARGER :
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
        case (state)
            IDLE, FAULT: begin
                on <= 0; pwr_en_n <= 1;
                if (commit) begin
                    want_f <= word[31:25]; want_w <= word[24:18]; want <= word[17:15]; charger <= pd; low_only <= may_f[3]; timer <= 0;
                    reason <= !pwr ? LOST : !rails ? RAIL : (!known || fid != word[31:25] || wid != word[24:18]) ? IDENT :
                              stranger || (word[17] && !may_w[2]) || (word[16] && !may_f[1]) || (word[15] && !may_f[0]) ? REFUSED :
                              (word[17] && !pd) ? CHARGER : !prot_n ? PROTECT : (word[17:15] & live) != 0 ? CONTACT : NONE;
                    state <= (!pwr || !rails || !known || fid != word[31:25] || wid != word[24:18] || stranger || (word[17] && (!may_w[2] || !pd)) ||
                              (word[16] && !may_f[1]) || (word[15] && !may_f[0]) || !prot_n || (word[17:15] & live) != 0) ? FAULT : BIASED;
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

    // --- outputs. LOCK stops the routing logic and the setting latches first, then the outputs turn on
    reg arm1 = 1, drive = 0; reg [4:0] wait_ = 0;
    wire well = state == ON && seen == NONE && router_go && window;
    always @(posedge clk) begin
        arm1 <= arm_clk;
        if (!drive && !lock) begin
            wait_ <= 0;
            if (arm_clk && !arm1 && x_arm && well) lock <= 1;
        end else if (!(well && x_arm)) begin                                            // off. LOCK stays a little longer than the outputs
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
