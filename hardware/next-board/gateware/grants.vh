// Written by hardware/next-board/grants.py. Do not edit
// {fast [7], wide [7], modes [4], may5 [1], need5 [1], feed5 [1], feedio [1], low [1], blo [6], bhi [6], elo [6], ehi [6], aio [8], a5 [8]}
localparam [7:0] POLICY = 8'heb;
localparam GRANT = 63;
localparam [11:0] IO_MAX = 380, V5_MAX = 475, SHARED_MAX = 500, USB_MAX = 155;   // mA
function [63:0] grant_of(input [7:0] who);           // {there is such an entry, its fields}
    case (who)
        8'h01, 8'h02, 8'h03, 8'h04, 8'h05, 8'h06, 8'h08, 8'h09, 8'h0a, 8'h0b, 8'h0c, 8'h0e, 8'h0f, 8'h10, 8'h11, 8'h12, 8'h13, 8'h14: grant_of = {1'b1, 7'h1, 7'h0, 4'h6, 1'd1, 1'd0, 1'd1, 1'd1, 1'd0, 6'd25, 6'd50, 6'd12, 6'd50, 8'd0, 8'd0};        // Labelled breakout
        8'h07, 8'h0d: grant_of = {1'b1, 7'h1, 7'h0, 4'h6, 1'd1, 1'd0, 1'd1, 1'd1, 1'd0, 6'd50, 6'd50, 6'd50, 6'd50, 8'd0, 8'd0};        // Labelled breakout
        8'h20, 8'h21, 8'h22: grant_of = {1'b1, 7'h4, 7'h0, 4'h4, 1'd0, 1'd0, 1'd0, 1'd0, 1'd0, 6'd30, 6'd50, 6'd63, 6'd0, 8'd126, 8'd0};        // RS-485 and RS-422
        8'h28: grant_of = {1'b1, 7'h8, 7'h0, 4'h4, 1'd1, 1'd1, 1'd0, 1'd0, 1'd0, 6'd25, 6'd50, 6'd63, 6'd0, 8'd1, 8'd130};        // CAN
        8'h30, 8'h31, 8'h32: grant_of = {1'b1, 7'h10, 7'h0, 4'h4, 1'd0, 1'd0, 1'd0, 1'd1, 1'd0, 6'd30, 6'd50, 6'd63, 6'd0, 8'd2, 8'd0};        // 1-Wire
        8'h38, 8'h39, 8'h3a, 8'h3b, 8'h3c, 8'h3d: grant_of = {1'b1, 7'h64, 7'h0, 4'h4, 1'd0, 1'd0, 1'd0, 1'd1, 1'd1, 6'd33, 6'd33, 6'd63, 6'd0, 8'd0, 8'd0};        // Pmod
        8'h40, 8'h41, 8'h42, 8'h43, 8'h44, 8'h45: grant_of = {1'b1, 7'h38, 7'h0, 4'h4, 1'd0, 1'd0, 1'd0, 1'd1, 1'd1, 6'd33, 6'd33, 6'd63, 6'd0, 8'd0, 8'd0};        // Qwiic
        8'h48, 8'h49: grant_of = {1'b1, 7'h58, 7'h0, 4'h2, 1'd0, 1'd0, 1'd0, 1'd0, 1'd0, 6'd63, 6'd0, 6'd12, 6'd50, 8'd0, 8'd0};        // Arm debug
        8'h50, 8'h51, 8'h52, 8'h53: grant_of = {1'b1, 7'h0, 7'h2, 4'h8, 1'd0, 1'd0, 1'd0, 1'd0, 1'd0, 6'd63, 6'd0, 6'd63, 6'd0, 8'd0, 8'd0};        // RS-232
        8'h58, 8'h59: grant_of = {1'b1, 7'h0, 7'h0, 4'h2, 1'd0, 1'd0, 1'd0, 1'd0, 1'd0, 6'd63, 6'd0, 6'd33, 6'd33, 8'd0, 8'd0};        // RJ45
        8'h81, 8'h82, 8'h83, 8'h84, 8'h85, 8'h86, 8'h88, 8'h89, 8'h8a, 8'h8b, 8'h8c, 8'h8e, 8'h8f, 8'h90, 8'h91, 8'h92, 8'h93, 8'h94, 8'hb0, 8'hb1, 8'hb2, 8'hb8, 8'hb9, 8'hba, 8'hbb, 8'hbc, 8'hbd, 8'hc0, 8'hc1, 8'hc2, 8'hc3, 8'hc4, 8'hc5, 8'hc8, 8'hc9: grant_of = {1'b1, 7'h0, 7'h0, 4'h2, 1'd0, 1'd0, 1'd0, 1'd0, 1'd0, 6'd63, 6'd0, 6'd12, 6'd50, 8'd0, 8'd0};        // Loose wires
        8'h87, 8'h8d: grant_of = {1'b1, 7'h0, 7'h0, 4'h2, 1'd0, 1'd0, 1'd0, 1'd0, 1'd0, 6'd63, 6'd0, 6'd50, 6'd50, 8'd0, 8'd0};        // Loose wires
        default: grant_of = 64'd0;
    endcase
endfunction
