# VNL driver board (KiCad)

Draft schematic for the board in [docs/board.md](../../docs/board.md).
Parts: [docs/board_bom.csv](../../docs/board_bom.csv).

- `vnl_board.kicad_sch`: one A1 sheet, one dashed box per block. Nets are
  joined by labels, not drawn wires. **KiCad 10 format** (symbols updated
  from the KiCad 10 library; U6 and JP1 rewired after their pins moved).
  Re-run ERC after opening.
- `vnl_board.pdf`: printable copy of the first (KiCad 7) draft.
- `vnl_board.kicad_pcb`: first layout, 100 x 80 mm, 2 layers, OSH Park
  rules (0.2 mm track/space, 0.3 mm drill). KiCad 7 format, opens in 10.
  Terminals on the bottom edge, USB-C on the left edge, ESP32 antenna at the
  top edge (no copper under it). Signals autorouted (Freerouting), power nets
  0.8 mm, GND poured on both layers. DRC: 0 unrouted, 0 copper errors; only
  silkscreen overlaps left. Review the routing before ordering.
- `vnl_board.kicad_pro`: rules and net classes (Power = VIN_RAW, VIN_F,
  +12V, BUCK_SW, BUCK_OUT).
- `vnl_board.pretty/` + `fp-lib-table`: every footprint the board uses, frozen from KiCad 7's library so a KiCad 10 "Update footprints" can't move pads under the routing. Changed from stock: ESP32 thermal vias 0.3 mm drill (OSH Park minimum), MSOP-10 without its 0.2 mm local clearance, USB-C shield pads numbered SH (KiCad 10 symbol) with solid ground.
- `vnl_board.kicad_dru`: pads of the same part may sit 0.15 mm apart (fine-pitch ICs).
- `renders/`: top and bottom copper.
- `gen/`: scripts that wrote the first schematic and layout. Don't
  regenerate: edit in KiCad from now on.

Before ordering: run ERC and DRC in KiCad, "Update PCB from Schematic" (footprints match by symbol), refill zones (B), and check the SKC6812RGBW-WS pin order
against its datasheet (the symbol is KiCad's SK6812).
