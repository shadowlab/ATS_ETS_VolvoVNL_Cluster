# VNL driver board (KiCad)

Draft schematic for the board in [docs/board.md](../../docs/board.md).
Parts: [docs/board_bom.csv](../../docs/board_bom.csv).

- `vnl_board.kicad_sch`: one A1 sheet, one dashed box per block. Nets are
  joined by labels, not drawn wires. Made with KiCad 7, so it opens in 7, 8 or 9.
- `vnl_board.pdf`: printable copy.
- `gen/`: the script that writes the schematic (`python gen/board.py vnl_board.kicad_sch`,
  needs `pip install kiutils` and KiCad's symbol library). Once you edit the
  schematic by hand in KiCad, stop regenerating it.

Before layout: run ERC in KiCad, and check the SKC6812RGBW-WS pin order
against its datasheet (the symbol is KiCad's SK6812).
