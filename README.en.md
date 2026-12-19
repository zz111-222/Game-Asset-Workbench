# Game Asset Workbench
Version 1.0.0 · Windows x64 portable edition

## Getting started

1. Extract the entire ZIP to a writable local directory. Keep GameAssetWorkbench.exe alongside _internal and double-click the executable. The desktop shell uses Microsoft Edge WebView2 Runtime and .NET Framework 4.8 on Windows 10 or 11 x64. Python libraries, FFmpeg, FFprobe and the starter library ship in the folder. Processing runs locally.
2. Ember Run starts playing on first launch. Use the top tabs to choose Sprites, Textures & UI or Audio. Switch the interface language with 中 / EN in the upper right.
3. Choose the tool before importing. Click Import to select one or more files, or use the adjacent folder button to read that folder's immediate files. A batch of images is sorted numerically by filename. Videos and audio clips appear as individual assets.
4. Select an output location using the folder button at the bottom right. Exports defaults to a folder beside the application. Each successful export publishes a new timestamped directory with a unique suffix. Copy the path from the completion dialog. The app reads source files and writes processed results to the export directory.
5. Generate demo creates a fresh set under Demo, entirely offline. It includes a 12-frame runner, an 8-frame crystal, a green-screen video, a stone tile, three portraits, three icons, a nine-slice panel, two sound effects and a stereo music loop.

## Sprites

Select Green Sprint.mp4. Set the start time, sampling FPS and frame limit. Enable Color key. Click the eyedropper and pick the background in the original frame. Press Esc to cancel sampling. Tolerance removes colors close to the key. Feather adjusts the transition width. Edge cleanup estimates foreground color from interior pixels to reduce white halos and spill. Lower tolerance when the background resembles part of the character.

Feet aligns the bottom and horizontal center of the visible subject. Centroid stabilizes the alpha-weighted center of mass. Off keeps intentional motion. Empty frames retain their timing. Pixel Snap resamples premultiplied color to a lower-resolution grid and converts alpha to 0 or 255. A 3 px block reduces a 252 × 228 frame to 84 × 76. Turn it off for partially transparent hair or glows.

Press Space to play or pause, use the arrow keys to step through frames, or scrub the timeline. Onion overlays the previous and next frames. Guides mark the shared pivot. Scroll to zoom and drag to pan. Click the zoom percentage for actual pixels, or the corner icon to fit. Original compares the source with the result. Export uses the processing parameters.

Sheet displays the layout. Set columns and padding on each side of a cell. The default output is transparent sheet.png with the selected JSON files. RPG Maker character mode takes exactly 12 frames and produces an unpadded $Character.png. Use three poses per row in down, left, right and up order. Supply separate directions for a walking character. The bundled runner demonstrates one direction.

## Engine integration

The JSON files use the workbench's gaw/1 interchange schema for import tools and scripts. Load the PNG and the corresponding JSON in your project. Shared fields include image, frameWidth, frameHeight, columns, rows, count, padding, fps, pivot and frames. Frames are in playback order.

• Godot 4. In godot.json, region is [x, y, width, height] measured from the top left. Assign the PNG to AtlasTexture.atlas and use the region to build a Rect2. Call SpriteFrames.add_frame in sequence and set the animation speed from fps. For a custom pivot, disable AnimatedSprite2D.centered and apply the exported offset.
• Unity. In unity.json, rect is in pixels from the bottom left and pivot is normalized within each frame. The custom alignment value is 9. Pass the Texture2D, rect and pivot to Sprite.Create or map the metadata to SpriteRect in an editor importer.
• RPG Maker MV/MZ. A plugin can read rpgmaker.json and call Sprite.setFrame(sx, sy, sw, sh). For character mode, place the PNG in img/characters and retain the $ prefix. The direction codes are 2, 4, 6 and 8. Pattern indices range from 0 to 2.

## Textures & UI

• Tile. Use the 3 × 3 view to inspect repetition. Start with a blend width of 0 to see the source seams. Increase the width to feather offset samples across the discontinuities. Compare the original, seamless, height and normal maps below the canvas. Flip the green channel for the opposite Y convention. The export includes tile.png, height.png and normal.png.
• Portrait. Transparent PNGs give the clearest subject bounds. Set the canvas size, horizontal center and vertical guide. Register the top, middle or feet of each subject on the same line. The tool preserves proportions. Select individual images below the preview to review the batch.
• Icon. Set a square output size and an inset percentage for each side. The tool crops transparent padding, scales proportionally and centers the result. Completely transparent images require a visible subject.
• 9-slice. Specify fixed left, right, top and bottom margins. Leave at least one center pixel along both axes in the source and destination. Corners stay at their original size. Edges stretch along one axis and the center stretches along two. Export includes the source PNG, stretched PNG and border metadata.
• Export processes the full batch. The file art.json records settings, output names, dimensions and guides or borders. Each batch member has a separate numbered subfolder.

## Audio

Click the waveform to seek. Original auditions the source. The volume slider adjusts monitoring only. Output uses 48 kHz. Mono and stereo are retained. Multichannel audio is mixed to stereo. Select WAV PCM 16-bit, OGG Vorbis or both.

• SFX. The silence threshold uses 16-bit PCM amplitude units. At zero, trimming stops at the first nonzero sample in either channel. Pre-roll preserves a specified number of milliseconds before the onset. Raise the threshold to ignore noise. Star Pickup.wav has about 180 ms of leading silence.
• Loudness matching. The app measures integrated loudness with EBU R128 and applies gain with about 1 dB of peak headroom. Clips shorter than 400 ms and signals below the loudness gate use RMS dBFS. Peak limiting can leave the result below the requested target. Check the readings below the waveform.
• Variations. Export the base effect plus up to 12 pitch and low-pass combinations. Pitch uses semitones. Resampling also changes the duration. Select a take to audition it. Export includes every configured take.
• BGM. Set start and end in milliseconds, with 0 for the end of the track. The tool searches nearby zero crossings, compares phase correlation across the overlap and crossfades both channels using shared cut points. Overlap shortens the period. The fade is capped at one third of the selected region. Listen on repeat to check timing and tails. OGG carries LOOPSTART and LOOPLENGTH tags. Repeat the whole WAV directly. The audio.json file records sample frames per channel, actual cuts, levels, gain and variation parameters.

## Limits and storage

Import up to 240 files at a time. Image formats include PNG, JPEG, BMP, WebP, TGA and TIFF. Video formats include MP4, MKV, MOV, WebM, AVI, M4V and GIF. Audio formats include WAV, OGG, MP3, FLAC, M4A, AAC, Opus and AIFF. A container must include a decodable stream of the selected type.

Each image can have up to 16,777,216 pixels. Processed sprite frames share a 42,000,000 pixel budget. A sheet can have up to 64,000,000 pixels and 16,384 pixels per side. Each video extraction is limited to 200,000,000 input pixels. Higher-resolution videos start with a lower frame limit. Process shorter segments, lower the sampling rate or increase the Pixel Snap block size as needed. Audio is limited to 10 minutes. Choose a loop of at least 20 ms.

Language and custom output preferences are stored in Workspace/preferences.json. Imported assets and edits belong to the current session. Export results before closing. Closing cancels active work, stops media processes and shuts down the local service. Move the entire directory to relocate the application. For startup issues, see startup-error.log or Workspace/workbench.log. Component information is included in Third-party notices.txt.
