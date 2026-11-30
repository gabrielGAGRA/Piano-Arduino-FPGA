// Descricao: Tabela combinacional de offsets de partituras para a Mega-ROM.
// Funcionamento: Mapeia o indice da musica (0..46) no endereco base dentro da Mega-ROM.

`timescale 1ns / 1ps
`default_nettype none

module tabela_offsets_partituras #(
  parameter AddrWidth = 14
)(
  input  wire [5:0]           musica_id,
  output reg  [AddrWidth-1:0] base_addr
);

  always @* begin
    base_addr = {AddrWidth{1'b0}};
    case (musica_id)
      6'd0:  base_addr = 14'd0;     // Africa
      6'd1:  base_addr = 14'd0;     // AnotherMedium
      6'd2:  base_addr = 14'd1;     // AxelF
      6'd3:  base_addr = 14'd124;   // BadRomance
      6'd4:  base_addr = 14'd0;     // BadGuy
      6'd5:  base_addr = 14'd1002;  // BeatIt
      6'd6:  base_addr = 14'd1187;  // CarelessWhisper
      6'd7:  base_addr = 14'd1985;  // Clair_de_Lune_melodia
      6'd8:  base_addr = 14'd3009;  // Clocks
      6'd9:  base_addr = 14'd0;     // CrabRave
      6'd10: base_addr = 14'd0;     // DancingQueen
      6'd11: base_addr = 14'd0;     // DjGotUsFallingInLove
      6'd12: base_addr = 14'd0;     // Dynamite
      6'd13: base_addr = 14'd0;     // FlightOfBumblebee
      6'd14: base_addr = 14'd3017;  // FukashigiNoCarte
      6'd15: base_addr = 14'd3564;  // Golden
      6'd16: base_addr = 14'd4093;  // GoldenWind
      6'd17: base_addr = 14'd4233;  // HarryPotter
      6'd18: base_addr = 14'd4638;  // HeadOverHeels
      6'd19: base_addr = 14'd5244;  // HeyJude
      6'd20: base_addr = 14'd0;     // Hysteria
      6'd21: base_addr = 14'd7241;  // Korobeiniki
      6'd22: base_addr = 14'd0;     // LTheme
      6'd23: base_addr = 14'd7400;  // Magnetic
      6'd24: base_addr = 14'd7745;  // Mario
      6'd25: base_addr = 14'd11346; // Megalovania
      6'd26: base_addr = 14'd8658;  // MorningFlower
      6'd27: base_addr = 14'd8168;  // MoonlightSonata3Mvt
      6'd28: base_addr = 14'd0;     // MyCastleTown
      6'd29: base_addr = 14'd8696;  // NeverGonnaGiveYouUp
      6'd30: base_addr = 14'd9288;  // Numb
      6'd31: base_addr = 14'd9538;  // PinkPanther
      6'd32: base_addr = 14'd0;     // Pirates
      6'd33: base_addr = 14'd10223; // SadnessAndSorrow
      6'd34: base_addr = 14'd0;     // ShopUndertale
      6'd35: base_addr = 14'd0;     // Sonic
      6'd36: base_addr = 14'd0;     // Spiderman
      6'd37: base_addr = 14'd8120;  // Sweden
      6'd38: base_addr = 14'd10328; // SweetChildOMine
      6'd39: base_addr = 14'd11167; // TakeOnMe
      6'd40: base_addr = 14'd0;     // Thomas
      6'd41: base_addr = 14'd0;     // Thunderstruck
      6'd42: base_addr = 14'd12237; // WeAreNumber
      6'd43: base_addr = 14'd12805; // WhenLoveTakesOver
      6'd44: base_addr = 14'd12898; // WiiSports
      6'd45: base_addr = 14'd0;     // YMCA
      6'd46: base_addr = 14'd13107; // ZeldaLostWoods
      default: base_addr = {AddrWidth{1'b0}};
    endcase
  end

endmodule

`default_nettype wire