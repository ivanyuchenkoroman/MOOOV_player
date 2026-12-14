# MOOOV_player 1.2.0

## New in 1.2.0: QC, a technical check of EXR without Nuke
- The "no entry" button in the bottom bar (next to zoom and info) opens the QC menu. Q turns the last check on and off, Shift+Q goes through the checks. The button turns red while a check is on; a badge at the bottom left shows the numbers, with a red dot when something is wrong.
- Checks, in the studio's order: Overbrights (above the threshold, 50 by default; 1 / 10 / 100 in the menu), Negatives, Grain (the studio's Nuke grain node: image + high-pass × 700 with black clamp and saturation 2.25; R / G / B shows one channel), NaN / Inf (checkers), Alpha (the studio's Nuke alpha node: alpha in green on black, no clamp; stats for solid, semi-transparent, out of range, NaN), Clamps (R = G = B), Hi-pass (boiling areas and forgotten masks), Blacks +4 EV. Problem pixels are shown in green over a dimmed picture.
- "All checks": a 3×3 sheet with every check on one frame.
- "EXR layers": a contact sheet of all layers in the file, to catch masks left in the hires.
- "Difference with plate": load a plate (or pick a layer you already have) and it goes on top in Difference mode. In Grain mode the plate sits next to the render in a split, so the grain can be compared.
- Checks play with the cache and work at ½ resolution too.
- Layers no longer show A / B letters; menus say "base clip" and "top layer".

## Also new since 1.1.1
- Comments: importance 0–5 on a meter of five marks (grey to red), sort by importance, delete all; importance goes into the PDF.
- Comments: trash button, drop or paste an image into the comment, older comments on a frame fade and then hide.
- Stickers: drag straight from the grid onto the frame, rotate stickers and images from the corners, seven new cow stickers.
- Timeline: snapping options (layer edges, clip joins, ends, playhead, In/Out; Alt skips) with guides, trim handles on hover, clip sound with volume and mute; zoom with the wheel and pan with the middle button; a fold above the timeline makes the lanes bigger. The edit strip shows only when there are layers or several clips.
- Playlist: files opened outside a playlist go to an "Opened — not saved" list; Save as Playlist keeps it.
- PDF export: the date is in the default file name.
- Space plays reliably after typing a comment or picking a drawing tool.

# MOOOV_player 1.1.1

## New in 1.1.1
- Pen pressure from a Wacom tablet now works in comments (also with Windows Ink turned off).
- Drawing without pressing "+" makes its own comment, "Sketch on frame". After Enter on a comment, new strokes on the same frame start a new one.
- Pen-friendly navigation: hold Shift and drag to pan, hold Ctrl and drag to zoom.
- Eraser (E): drag over a drawing to erase strokes; Cmd/Ctrl+Z brings them back.
- Stickers: the star button in the drawing panel opens a grid of stickers. Pick one and click the frame to put it; drag to move, corners to scale. "Open my stickers folder…" lets you add your own SVG or PNG.
- Timeline: layers snap to edges, the playhead, In/Out and other layers; trim a layer from either side; put the top layer at the start or end of the main edit; drag clips from the playlist onto the timeline.
- The cache keeps 2 seconds behind the playhead too, so stepping back is instant.
- PDF: the header says "Recorded with MOOOV_player <version> by <author>", with the date and file name highlighted. Fixed Acrobat crashing after opening an exported PDF.
- Thinner, smoother selection handles; antialiased drawing in the viewer.
- Windows installer in the player's style.

# MOOOV_player 1.1

## New in 1.1: Playlists
- A playlist panel on the left (P or Cmd/Ctrl+L): all the builds for a review in one player, no digging through folders.
- Each row shows a thumbnail, the name, frame range, duration and the number of comments.
- Add files by dropping them on the panel, with the new "Add to playlist" zone when dropping on the window, or from File → Add to Playlist.
- Drag rows to set the order before the client review; right-click to remove, reveal in Finder or add to the timeline.
- Several playlists: create, rename, switch, clear, delete. Search inside a playlist.
- ‹ › buttons and Page Up / Page Down go to the previous and next build.
- "Play All on Timeline" puts the whole playlist into edit mode.
- Playlists are kept between sessions; thumbnails are cached.

- EXR layers (AOVs): when a file has more than one layer (diffuse, specular, Z, cryptomatte …), a layer list appears next to the channel list at the bottom. The picked layer plays with the cache, exposure, channels and layer compare; one-channel layers (Z) show in grey, use exposure to bring depth into range. Info shows which layer you are on. The choice stays when you switch to another shot that has the same layer.
- The Comments panel opens only when you open it (Tab, Cmd/Ctrl+P or its tab on the right). A new drawing or comment no longer pops it open: you type the comment in a bubble right on the frame.

## Also in 1.1: layers — stack clips, blend them, compare them
- Drop files on the window: the middle zone asks "Add to edit" (top) or "Add as layer" (bottom). Or use File → Add Layers… (Cmd/Ctrl+Shift+C) and pick several sequences at once.
- Each clip goes on top of the stack and gets its own strip on the timeline, above A (or above the edit's clips). The top layer is at the top. There is no separate panel: everything is on the strip.
  - Right on the strip: blend mode (click it for the list: Normal, Add, Screen, Multiply, Overlay, Soft Light, Lighten, Darken, Difference), an opacity slider in 5% steps (drag it, the picture follows live), an eye to hide the layer, and × to remove it.
  - Icons on the strip: **i** shows the clip's metadata (path, format, resolution, bit depth, frames, size, look, offset); the half-circle turns the split compare on and off; the sun opens brightness (EV, per layer), opacity, blend mode, time offset and Reset.
  - ≡ in the middle opens the layer's menu. Right-click the strip for the same menu: brightness, opacity, offset, split, move up / down, swap with A, reset split.
  - Drag a strip left or right to shift the layer in time. It snaps to the start and to the playhead, and the tooltip shows the frame it starts on. Before its start the layer is not shown. The offset is also in the sun menu: type it, "Start here" (at the playhead) or "Sync" (back to 0).
  - Drag a strip up or down to change the order. A is a strip too: drag it up into the stack, and the clip that ends up at the bottom becomes the new A (it takes over the comments and the timeline). Each clip keeps its own blend mode, opacity, brightness and visibility when it moves.
  - A has the same controls: mode, opacity and the eye (hidden or faded A shows the viewer background under the layers). × on A removes it, and the layer above becomes A.
- Sequences with alpha (PNG, EXR, TIFF) lie over the layers below with their own transparency, like passes in a comp.
- Split shows a layer on one side of a wipe. Drag the yellow knob to move it, and drag either dot beside it to rotate it (Shift gives 15° steps). Double-click to reset. New layers come in with the split off; turn it on with the half-circle icon on the strip.
- All layers play and step in sync, frame by frame. Exposure, channels and view apply to all of them.
- A shorter layer holds its last frame. A layer's brightness adds to the global exposure.
- Edit → Swap A and Top Layer, Reset Split, Remove All Layers.

## Also in 1.1: In / Out — watch just the piece you need
- Press I to set the In point and O to set the Out point (or use the [▸ ◂] buttons next to Loop). Click a lit button again to clear that point; Alt+X clears both.
- Playback and the loop stay inside In–Out. Pressing Play outside the range starts from In.
- On the timeline the piece is highlighted between yellow brackets: drag a bracket to move it, right-click the track to set or clear In and Out.
- Home / End go to In / Out first, a second press goes to the very first / last frame.
- File info moved to Shift+I.

## Also in 1.1: reference images in comments
- New Image tool in the drawing panel: click the frame (or paste with Cmd/Ctrl+V, or drop an image file) to add a reference picture to the comment.
- Drag the picture to move it, drag its corners to scale it; Delete removes it.
- The picture belongs to its comment: it fades in and out with the ghost frames like the drawing, and goes into the PDF report.
- The picture is stored inside the comment file, so it travels with the shot.
- Opacity for drawings and reference images: 25%, 50%, 75% or 100%, next to the stroke size.
- Frame step buttons are now centred in their circles.
- Rounded drop-down lists and menus no longer show square corners.

# MOOOV_player 1.0

A fast, quiet player for VFX review: videos and image sequences, drawing on frames, comments and PDF reports, all in one window.

Developed by Ivaniuchenko Roman for [mooov.team](https://mooov.team).

## Playback
- Videos (MOV, MP4, MXF, MKV, AVI, WebM and more) and image sequences (EXR, PNG, JPG, TIFF, HDR, WebP).
- Open a single frame and the whole sequence is picked up, or open a folder.
- Frames are read ahead in parallel and kept in RAM: after the first pass, scrubbing and playback are instant.
- Speed from 0.25× to 4×, loop, frame-accurate stepping.
- Frame number in the source's own numbering (e.g. 1001) plus timecode.

## Viewing
- Exposure (EV), channels R / G / B / A / Luma, sRGB or Linear view, half resolution for heavy EXRs.
- Mattes 2.39, 2.35, 2:1, 1.85, 16:9, 4:3, 1:1, 4:5, 9:16, solid or see-through.
- Zoom, pan, 1:1 and fit to window.
- Info overlay (Shift+I): name, path, format, resolution, bit depth, duration, size. Click the path to open the folder.

## Drawing and comments
- Brush, arrow, rectangle and ellipse in several colours and sizes.
- Every drawing becomes a numbered comment on its frame.
- Hover a number on the frame to read the comment. Click it to write or edit the comment right on the image.
- Comments panel with cards: click to jump to the frame, double-click to edit.
- Nearby comments show as ghosts for a few frames around.
- Comments are saved automatically next to the media file, in a small .mooov.json file.

## PDF report
- One page per comment: number, frame, timecode, author, date, file, the text and the frame with the drawing.
- Dark layout in the app's style, ready to send to the team.

## Edit mode
- Drop several files onto the window and choose "Add to timeline".
- Clips play one after another on one timeline.
- Drag clips to change their order; right-click to remove one.
- Comments stay with their own clip and frame.

## Comfort
- Drag and drop: drop a file onto the window and choose "Open" or "Add to timeline".
- Space always plays and stops; almost everything has a hotkey.
- Opens from Finder or Explorer with "Open With", and from the folder context menu on Windows.
- One calm design: dark, round controls, the yellow accent of MOOOV.

## Platforms
- macOS 11+ (Apple Silicon), Windows 10/11 (64-bit).

## Known limits
- The order of clips in edit mode is not saved between sessions.
- The app is not signed: on first launch, macOS and Windows ask to confirm opening it.
