# VNL driver board (KiCad)

Draft schematic for the board in [docs/board.md](../../docs/board.md).
Parts: [docs/board_bom.csv](../../docs/board_bom.csv).

- `vnl_board.kicad_sch`: one A1 sheet, one dashed box per block. Nets are
  joined by labels, not drawn wires. **KiCad 10 format** (symbols updated
  from the KiCad 10 library; U6 and JP1 rewired after their pins moved).
  Re-run ERC after opening.
- `vnl_board.pdf`: printable copy of the first (KiCad 7) draft.
- `gen/`: the script that wrote the first draft. Don't regenerate: edit the
  schematic in KiCad from now on.

Before layout: run ERC in KiCad, and check the SKC6812RGBW-WS pin order
against its datasheet (the symbol is KiCad's SK6812).
