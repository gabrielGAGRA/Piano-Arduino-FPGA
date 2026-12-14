// Descricao: Tabela combinacional de offsets de partituras para a Mega-ROM.
// Funcionamento: Mapeia o indice da musica (0..53) no endereco base dentro da Mega-ROM.

`timescale 1ns / 1ps
`default_nettype none

module tabela_offsets_partituras #(
  parameter AddrWidth = 15
)(
  input  wire [5:0]           musica_id,
  output reg  [AddrWidth-1:0] base_addr
);

  always @* begin
    base_addr = {AddrWidth{1'b0}};
    case (musica_id)
      6'd0:  base_addr = 15'd0;     // Africa
      6'd1:  base_addr = 15'd586;   // Another_Medium
      6'd2:  base_addr = 15'd1225;  // Axel_F
      6'd3:  base_addr = 15'd1327;  // Bad_Guy
      6'd4:  base_addr = 15'd1521;  // Bad_Romance
      6'd5:  base_addr = 15'd2239;  // Beat_It
      6'd6:  base_addr = 15'd2396;  // Careless_Whisper
      6'd7:  base_addr = 15'd2564;  // Clair_de_Lune
      6'd8:  base_addr = 15'd3588;  // Clocks
      6'd9:  base_addr = 15'd4612;  // Crab_Rave
      6'd10: base_addr = 15'd4689;  // Dancing_Queen
      6'd11: base_addr = 15'd5021;  // Dj_Got_Us_Falling_In_Love
      6'd12: base_addr = 15'd5470;  // Do_Re_Mi_Fa
      6'd13: base_addr = 15'd5478;  // Dynamite
      6'd14: base_addr = 15'd5819;  // Flight_Of_Bumblebee
      6'd15: base_addr = 15'd5997;  // Fukashigi_No_Carte
      6'd16: base_addr = 15'd6132;  // Golden
      6'd17: base_addr = 15'd6344;  // Golden_Wind
      6'd18: base_addr = 15'd6454;  // Harry_Potter
      6'd19: base_addr = 15'd6523;  // Head_Over_Heels
      6'd20: base_addr = 15'd6691;  // Hey_Jude
      6'd21: base_addr = 15'd7062;  // Homem_Aranha_1900
      6'd22: base_addr = 15'd7097;  // Hysteria
      6'd23: base_addr = 15'd7831;  // Imperial_March
      6'd24: base_addr = 15'd8492;  // Interestelar
      6'd25: base_addr = 15'd8820;  // Jump_Up_Super_Star
      6'd26: base_addr = 15'd9309;  // Korobeiniki
      6'd27: base_addr = 15'd9386;  // L_Theme
      6'd28: base_addr = 15'd9731;  // Magnetic
      6'd29: base_addr = 15'd9942;  // Mario
      6'd30: base_addr = 15'd10237; // Minecraft_Sweden
      6'd31: base_addr = 15'd10321; // Moonlight_Sonata_3mvt
      6'd32: base_addr = 15'd10636; // Morning_Flower
      6'd33: base_addr = 15'd10666; // My_Castle_Town
      6'd34: base_addr = 15'd10884; // Never_Gonna_Give_You_Up
      6'd35: base_addr = 15'd11030; // New_Donk_City
      6'd36: base_addr = 15'd11492; // Numb
      6'd37: base_addr = 15'd11875; // Pink_Panther
      6'd38: base_addr = 15'd11952; // Pirates
      6'd39: base_addr = 15'd12013; // Radio_Ga_Ga
      6'd40: base_addr = 15'd12177; // Sadness_And_Sorrow
      6'd41: base_addr = 15'd12253; // Shop_Undertale
      6'd42: base_addr = 15'd12347; // Sonic
      6'd43: base_addr = 15'd12508; // Sweet_Child_O_Mine
      6'd44: base_addr = 15'd12699; // Take_On_Me
      6'd45: base_addr = 15'd12809; // Thomas
      6'd46: base_addr = 15'd12848; // Thunderstruck
      6'd47: base_addr = 15'd13482; // Traitors_Requiem
      6'd48: base_addr = 15'd13779; // Undertale_Megalovania
      6'd49: base_addr = 15'd14723; // We_Are_Number_One
      6'd50: base_addr = 15'd14769; // When_Love_Takes_Over
      6'd51: base_addr = 15'd14835; // Wii_Sports
      6'd52: base_addr = 15'd14988; // YMCA
      6'd53: base_addr = 15'd15381; // Zelda_Lost_Woods

      default: base_addr = {AddrWidth{1'b0}};
    endcase
  end

endmodule

`default_nettype wire
