# Embroider screen (prototype 1.2, approved)

Out of scope for MVP 2: session time in the footer and the "Histórico" button (MVP 3), the "Linhas" button (MVP 4). Leave them out.

## Layout
- Header (60px, bg #FBF8F3, bottom border #E1D7C6): "‹ Projetos" back link, project name (Lora 21px), view-mode segmented control, flexible space, Undo and Redo icon buttons (44×40, aria-labels "Desfazer"/"Refazer").
- Center: the chart. Right: side panel, 320px, bg #FBF8F3, left border #E1D7C6.
- Footer (64px): line 1 = hover info in the middle, "<n>% concluído" on the right, and the discreet "Salvo às hh:mm" (grey #6B635A, small). Line 2, centered, 13px grey: "Clique ou arraste: marcar ponto a ponto · Shift + arrastar: marcar área · Ctrl + Shift + arrastar: desmarcar área · Roda do mouse: zoom · Botão direito: mover · Setas e Espaço: marcar pelo teclado · P: próximo ponto que falta · 0: gráfico inteiro · Esc: todas as cores".

## Chart (#24, #25)
- Fabric cells #E9E2D4 by default. The side panel offers darker ones (#9A958C, #7F8FA6, #5E7A66), kept per project, so light threads stand out. Grid lines black at 55% opacity, 1px; every 10th line 2px solid black; outer border 2px black.
- Row and column numbers at 1, 10, 20, … (12px, #6B635A), always visible on the edges while scrolling and zooming.
- Center arrows (small triangles, #8C8172) on all four sides, pointing to the middle row and column.
- The mouse wheel zooms around the pointer (no Ctrl needed) and dragging with the right button (or the middle one) moves the chart; Shift + wheel scrolls sideways; a trackpad that reports pixels scrolls; "+" and "−" zoom from the keyboard. The left button only marks. The same wheel and drag work on every screen that shows the chart. Key 0 fits the whole chart ("Ver o gráfico inteiro"). Must stay smooth on a 300×300 chart (RNF07).
- Hover info in the footer: "Linha r · Coluna c · <symbol> <color name>" or "… · tecido"; with no hover: "Passe o mouse sobre o gráfico".

## View modes (#21)
- Segmented control "Original | Símbolos | Cor + símbolo"; default "Cor + símbolo". Selected button: bg #4F6B58, white, bold; others bg #FBF8F3; border #D8CCB8.
- Original: color only. Símbolos: white cell with the symbol. Cor + símbolo: color with the symbol in a contrasting ink.

## Marking (#27, #23, #28, #29)
- Click toggles a stitch. Drag: the first cell's new value is applied to every stitch the pointer enters. Fabric is never marked.
- Done stitch: in the color modes, the color mixed 65% with #FBF8F3; in Símbolos, the done cell color; in every mode, no symbol and a thick dark cross (#2E2A26) with a light edge.
- Keyboard (#66): the chart is in the Tab order. Reached with Tab, one cell is highlighted (dark line between two white ones; the middle of the view the first time, then the last one clicked, moved to or found with P). The arrows move it and the view follows; Space marks or unmarks it, one step each. The footer describes the highlighted cell as on hover. The first arrow or Space after a click only shows the highlight. A click or leaving the chart hides it.
- Shift + drag: area selection, a white 2px line beside (outside) a blue #2F6FB0 2px solid border, so it shows on dark fabrics, fill rgba(47,111,176,0.14), live label above it "Marcar N pontos (todas as cores)" or "(<color name in lowercase>)". Ctrl + Shift + drag: unmark, dashed border, "Desmarcar N pontos …". Only stitches of the active color (or all colors when none is active) change; applied on mouse up. Esc during the drag cancels only the area.

## Saving (#48)
- Save on every change, with no Save button. Only "Salvo às hh:mm" in the footer.

## Undo/redo (#47)
- Header buttons, Ctrl+Z and Ctrl+Y. One click, one drag or one area = one step.

## Side panel (#30, #31, #22, #51, #32)
- Heading "CORES" (12px, bold, letter-spaced, #6B635A) with a "Todas as cores" button on the right (selected style = sage #4F6B58, white, when no color is active).
- One card per color: 32px swatch with the symbol, code in bold (e.g. "Anchor 00398") with "%" on the right, name with "<done> de <total>" on the right, then a 5px progress bar (#9C9384; sage when active). Active card: 2px #4F6B58 border, bg #EEF3EE. Clicking the active card again deactivates it.
- With an active color, all other stitches drop to 20% opacity, with no extra button. Zoom and navigation keep working. Click, drag, area and keyboard only mark or unmark stitches of the active color; a drag that starts on another color or on the fabric marks nothing (#174).
- Esc (outside a drag) returns to "Todas as cores". Tab moves between buttons and the chart; the active color is chosen in the side panel.
- Button "Próximo ponto que falta" (or "… (<color>)" when a color is active), key P: jumps to the next missing stitch in reading order after the current one, scrolls to it, shows a blue ring (#2F6FB0) and the footer note "Próximo que falta: linha r, coluna c · <symbol> <name>", or "Não falta nenhum ponto." / "Não falta nenhum ponto desta cor."
- Button "Ver o gráfico inteiro", key 0.
- Bottom of the panel: "Projeto" with "<done> de <total> · <n>%" and a 6px terracotta bar (#A04A28).

## Reopen (#26)
- Reopening a project restores its position, zoom, view mode and active color.
