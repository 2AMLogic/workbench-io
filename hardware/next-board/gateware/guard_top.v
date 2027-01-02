// The guard on its chip: the iCE40UP5K's own 48 MHz oscillator divided by 8. Pins: guard.pcf.
`default_nettype none
module guard_top (
    input wire s_sck, input wire s_mosi, input wire guard_ss_n, output wire guard_q, output wire id_load_n, output wire id_ck, input wire id_q,
    input wire pwr_ok, input wire rails_ok, input wire pd_ok, input wire vl_source_ok, input wire vl_low_ok, input wire vccio_live, input wire v5sw_live_n,
    input wire hv_live_n, input wire sup_flt_n, input wire hv_flt_n, input wire ff_n, input wire window_ok, input wire x_arm, input wire x_arm_clk, input wire go, input wire rclk_sig,
    output wire pwr_rclk, output wire pwr_en_n, output wire vccio_en, output wire v5sw_en, output wire hv_en, output wire lock, output wire rclk_sig_g,
    output wire out_en, output wire out_en_n
);
    wire clk;
    SB_HFOSC #(.CLKHF_DIV("0b11")) osc (.CLKHFPU(1'b1), .CLKHFEN(1'b1), .CLKHF(clk));
    guard g (.clk(clk), .s_sck(s_sck), .s_mosi(s_mosi), .ss_n(guard_ss_n), .guard_q(guard_q), .id_load_n(id_load_n), .id_ck(id_ck), .id_q(id_q), .pwr_ok(pwr_ok),
        .rails_ok(rails_ok), .pd_ok(pd_ok), .vl_source_ok(vl_source_ok), .vl_low_ok(vl_low_ok), .vccio_live(vccio_live), .v5sw_live_n(v5sw_live_n), .hv_live_n(hv_live_n),
        .sup_flt_n(sup_flt_n), .hv_flt_n(hv_flt_n), .ff_n(ff_n), .window_ok(window_ok), .x_arm(x_arm), .x_arm_clk(x_arm_clk), .go(go), .rclk_sig(rclk_sig), .pwr_rclk(pwr_rclk), .pwr_en_n(pwr_en_n),
        .vccio_en(vccio_en), .v5sw_en(v5sw_en), .hv_en(hv_en), .lock(lock), .rclk_sig_g(rclk_sig_g), .out_en(out_en), .out_en_n(out_en_n));
endmodule
