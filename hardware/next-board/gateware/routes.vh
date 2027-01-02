// Written by hardware/next-board/grants.py. Do not edit
localparam [7:0] POLICY = 8'heb;
// Is this byte what the entry's route has at this address? Off everywhere else. Address 23 holds the entry itself
function route_ok(input [7:0] who, input [5:0] at, input [7:0] value);
    reg [5:0] kind; reg [7:0] right;
    begin
        case (who)
            8'h01, 8'h02, 8'h03, 8'h08, 8'h09, 8'h10, 8'h11, 8'h12, 8'h13, 8'h14, 8'h81, 8'h82, 8'h83, 8'h88, 8'h89, 8'h90, 8'h91, 8'h92, 8'h93, 8'h94: kind = 6'd1;        // uart_tx uart_tx_115200 uart_tx_9600 sent dshot600 wwvb dcf77 msf pocsag aiken
            8'h04, 8'h05, 8'h06, 8'h84, 8'h85, 8'h86: kind = 6'd2;        // uart_rx uart_rx_115200 uart_rx_9600
            8'h07, 8'h87: kind = 6'd3;        // ws2812
            8'h0a, 8'h8a: kind = 6'd4;        // quadrature
            8'h0b, 8'h8b: kind = 6'd5;        // mdio
            8'h0c, 8'h31, 8'h32, 8'h8c, 8'hb1, 8'hb2: kind = 6'd6;        // dht22 teds microlan
            8'h0d, 8'h8d: kind = 6'd7;        // sdi12
            8'h0e, 8'h8e: kind = 6'd8;        // quad_decode
            8'h0f, 8'h8f: kind = 6'd9;        // spi_monitor
            8'h20: kind = 6'd10;        // modbus_rtu
            8'h21: kind = 6'd11;        // ssi
            8'h22: kind = 6'd12;        // endat
            8'h28: kind = 6'd13;        // can_2a
            8'h30, 8'hb0: kind = 6'd14;        // onewire_master
            8'h38, 8'h39, 8'h3a, 8'h3b, 8'h3c, 8'hb8, 8'hb9, 8'hba, 8'hbb, 8'hbc: kind = 6'd15;        // spi_mode0 spi_mode1 spi_mode2 spi_mode3 spi_mode0_burst3
            8'h3d, 8'hbd: kind = 6'd16;        // i2s_tx
            8'h40, 8'h41, 8'h42, 8'h43, 8'h44, 8'h45, 8'hc0, 8'hc1, 8'hc2, 8'hc3, 8'hc4, 8'hc5: kind = 6'd17;        // i2c_std i2c_fast i2c_std_sr i2c_std_sr_poll i2c_fast_sr i2c_fast_sr_poll
            8'h48, 8'hc8: kind = 6'd18;        // swd_probe
            8'h49, 8'hc9: kind = 6'd19;        // jtag_probe
            8'h50, 8'h51: kind = 6'd20;        // uart_tx_115200 uart_tx_9600
            8'h52, 8'h53: kind = 6'd21;        // uart_rx_115200 uart_rx_9600
            8'h58, 8'h59: kind = 6'd22;        // eth_10bt_p eth_10bt_n
            default: kind = 6'd0;
        endcase
        right = at == 6'd23 ? who : (at >= 6'd24 && at < 6'd40) ? 8'h1f : 8'h00;
        case ({kind, at})
            {6'd1, 6'd8}: right = 8'h40;
            {6'd2, 6'd25}: right = 8'h11;
            {6'd3, 6'd15}: right = 8'h47;
            {6'd4, 6'd24}: right = 8'h10;
            {6'd4, 6'd25}: right = 8'h11;
            {6'd5, 6'd0}: right = 8'h88;
            {6'd5, 6'd1}: right = 8'h49;
            {6'd5, 6'd32}: right = 8'h00;
            {6'd6, 6'd0}: right = 8'h88;
            {6'd6, 6'd32}: right = 8'h00;
            {6'd7, 6'd0}: right = 8'h40;
            {6'd7, 6'd24}: right = 8'h00;
            {6'd7, 6'd40}: right = 8'h81;
            {6'd8, 6'd32}: right = 8'h00;
            {6'd8, 6'd33}: right = 8'h01;
            {6'd9, 6'd32}: right = 8'h00;
            {6'd9, 6'd33}: right = 8'h01;
            {6'd9, 6'd34}: right = 8'h02;
            {6'd10, 6'd8}: right = 8'h40;
            {6'd10, 6'd9}: right = 8'h41;
            {6'd10, 6'd25}: right = 8'h10;
            {6'd11, 6'd8}: right = 8'h49;
            {6'd11, 6'd9}: right = 8'h7f;
            {6'd11, 6'd32}: right = 8'h11;
            {6'd12, 6'd8}: right = 8'h40;
            {6'd12, 6'd9}: right = 8'h7f;
            {6'd12, 6'd10}: right = 8'h41;
            {6'd12, 6'd11}: right = 8'h42;
            {6'd13, 6'd8}: right = 8'h40;
            {6'd13, 6'd24}: right = 8'h10;
            {6'd14, 6'd0}: right = 8'h8b;
            {6'd14, 6'd35}: right = 8'h00;
            {6'd15, 6'd0}: right = 8'h48;
            {6'd15, 6'd1}: right = 8'h49;
            {6'd15, 6'd3}: right = 8'h4b;
            {6'd15, 6'd34}: right = 8'h02;
            {6'd16, 6'd0}: right = 8'h45;
            {6'd16, 6'd1}: right = 8'h47;
            {6'd16, 6'd3}: right = 8'h46;
            {6'd17, 6'd2}: right = 8'h8a;
            {6'd17, 6'd3}: right = 8'h8b;
            {6'd17, 6'd34}: right = 8'h02;
            {6'd17, 6'd35}: right = 8'h03;
            {6'd18, 6'd4}: right = 8'h8b;
            {6'd18, 6'd5}: right = 8'h4a;
            {6'd18, 6'd35}: right = 8'h04;
            {6'd19, 6'd4}: right = 8'h48;
            {6'd19, 6'd5}: right = 8'h4b;
            {6'd19, 6'd8}: right = 8'h49;
            {6'd19, 6'd34}: right = 8'h10;
            {6'd20, 6'd16}: right = 8'h60;
            {6'd20, 6'd18}: right = 8'h7f;
            {6'd20, 6'd21}: right = 8'h01;
            {6'd21, 6'd18}: right = 8'h7f;
            {6'd21, 6'd21}: right = 8'h01;
            {6'd21, 6'd25}: right = 8'h39;
            {6'd22, 6'd20}: right = 8'h40;
            {6'd22, 6'd22}: right = 8'h88;
            default: ;
        endcase
        route_ok = kind != 6'd0 && value == right;
    end
endfunction
