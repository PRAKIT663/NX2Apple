# CueProbe (Connections EU, phase 0)

Finds out how the game plays its voice lines before any Thai subtitle is wired in.

- `cue_probe.h`, installed into the engine's `dm/host/hle_fs.c` by `install.py engine .`: while the game runs it records every RomFS file
  the game opens and every byte range it reads from `sound.cpk` to `Documents/ThaiLanguage/VoiceProbe-<session>.jsonl`
  (only when the `ThaiLanguage` folder exists). Game threads only copy into a bounded lock-free queue; one writer thread does the file I/O.
  `bank`, `cueId`, `cueName`, `mode`, `language` and `scene` are written as `unknown`: the device side does not guess them.
- `survey.py`, run on the runner after packing: the CPK table of contents of each `sound.cpk`, the ACB cue tables and the stream AWB
  of each `Voice/*/v_*.xfbin`, printed as names, counts and offsets. `cue_map.tsv` (artifact `cue-map`) lists the byte range in `sound.cpk`
  of every cue whose waveform is resolved exactly; the rest are counted as unresolved.

A read in the probe log that falls inside a `cue_map.tsv` range is evidence of that cue being streamed. If the voice waveforms are held
in memory (no reads while they play), or the CPK entry is compressed, the file layer cannot see cues and phase 1 needs another hook.
Nothing here changes RomFS, activation, frame rate, resolution, graphics, controls or saves.
