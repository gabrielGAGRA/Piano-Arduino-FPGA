// Descricao: Tabela combinacional de offsets de partituras para a Mega-ROM.
// Funcionamento: Mapeia o indice da musica (0..52) no endereco base dentro da Mega-ROM.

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
      6'd0: base_addr = 15'd1; // Africa
      6'd1: base_addr = 15'd587; // Another_Medium
      6'd2: base_addr = 15'd1226; // Axel_F
      6'd3: base_addr = 15'd1328; // Bad_Guy
      6'd4: base_addr = 15'd1522; // Bad_Romance
      6'd5: base_addr = 15'd2240; // Beat_It
      6'd6: base_addr = 15'd2397; // Careless_Whisper
      6'd7: base_addr = 15'd2580; // Clair_de_Lune
      6'd8: base_addr = 15'd3604; // Clocks
      6'd9: base_addr = 15'd4628; // Crab_Rave
      6'd10: base_addr = 15'd4681; // Dancing_Queen
      6'd11: base_addr = 15'd4829; // Dj_Got_Us_Falling_In_Love
      6'd12: base_addr = 15'd5278; // Do_Re_Mi_Fa
      6'd13: base_addr = 15'd5286; // Dynamite
      6'd14: base_addr = 15'd5627; // Flight_Of_Bumblebee
      6'd15: base_addr = 15'd5805; // Fukashigi_No_Carte
      6'd16: base_addr = 15'd6319; // Golden
      6'd17: base_addr = 15'd6780; // Golden_Wind
      6'd18: base_addr = 15'd6924; // Harry_Potter
      6'd19: base_addr = 15'd7334; // Head_Over_Heels
      6'd20: base_addr = 15'd7707; // Hey_Jude
      6'd21: base_addr = 15'd8078; // Homem_Aranha_1900
      6'd22: base_addr = 15'd8113; // Hysteria
      6'd23: base_addr = 15'd8847; // Imperial_March
      6'd24: base_addr = 15'd9508; // Interestelar
      6'd25: base_addr = 15'd9836; // Jump_Up_Super_Star
      6'd26: base_addr = 15'd10325; // Korobeiniki
      6'd27: base_addr = 15'd10438; // L_Theme
      6'd28: base_addr = 15'd10627; // Magnetic
      6'd29: base_addr = 15'd10868; // Mario
      6'd30: base_addr = 15'd11163; // Minecraft_Sweden
      6'd31: base_addr = 15'd11412; // Moonlight_Sonata_3mvt
      6'd32: base_addr = 15'd12190; // Morning_Flower
      6'd33: base_addr = 15'd12242; // My_Castle_Town
      6'd34: base_addr = 15'd12460; // Never_Gonna_Give_You_Up
      6'd35: base_addr = 15'd12607; // New_Donk_City
      6'd36: base_addr = 15'd13069; // Numb
      6'd37: base_addr = 15'd13297; // Pink_Panther
      6'd38: base_addr = 15'd13477; // Pirates
      6'd39: base_addr = 15'd13538; // Radio_Ga_Ga
      6'd40: base_addr = 15'd13781; // Sadness_And_Sorrow
      6'd41: base_addr = 15'd13899; // Shop_Undertale
      6'd42: base_addr = 15'd13993; // Sonic
      6'd43: base_addr = 15'd14154; // Sweet_Child_O_Mine
      6'd44: base_addr = 15'd14924; // Take_On_Me
      6'd45: base_addr = 15'd15169; // Thomas
      6'd46: base_addr = 15'd15222; // Thunderstruck
      6'd47: base_addr = 15'd15856; // Undertale_Megalovania
      6'd48: base_addr = 15'd16880; // We_Are_Number_One
      6'd49: base_addr = 15'd17329; // When_Love_Takes_Over
      6'd50: base_addr = 15'd17383; // Wii_Sports
      6'd51: base_addr = 15'd17536; // YMCA
      6'd52: base_addr = 15'd17929; // Zelda_Lost_Woods
      default: base_addr = {AddrWidth{1'b0}};
    endcase
  end

endmodule

`default_nettype wire
