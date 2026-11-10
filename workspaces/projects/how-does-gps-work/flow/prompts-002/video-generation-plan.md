# Video Generation Plan — GPS Short, Prompt Package 002

This is a standalone Google Flow generation package for the nine planned scene-plan shots. Each generation is independent, uses the same continuity language, and is silent: the approved narration is added during editing.

## Generation order and edit coverage

| Order | File | Existing shot | Flow duration | Final edit coverage |
|---:|---|---|---:|---:|
| 1 | `generation-001.json` | `shot-001` | 8 s | 0.000–6.500 s |
| 2 | `generation-002.json` | `shot-002` | 8 s | 6.500–14.100 s |
| 3 | `generation-003.json` | `shot-003` | 8 s | 14.100–22.100 s |
| 4 | `generation-004.json` | `shot-004` | 8 s | 22.100–30.100 s |
| 5 | `generation-005.json` | `shot-005` | 10 s | 30.100–38.300 s |
| 6 | `generation-006.json` | `shot-006` | 8 s | 38.300–46.100 s |
| 7 | `generation-007.json` | `shot-007` | 10 s | 46.100–54.600 s |
| 8 | `generation-008.json` | `shot-008` | 10 s | 54.600–62.600 s |
| 9 | `generation-009.json` | `shot-009` | 8 s | 62.600–69.643875 s |

Generated footage totals 78 seconds. The final edit uses 69.643875 seconds of that footage, trimming each generated clip to the existing scene-plan interval. No clip is stretched; the additional footage is headroom required by Flow's supported 8-second and 10-second durations.

## Continuity and technical safeguards

- Keep the same slim dark phone, single electric cyan-blue location pin, compact silver satellites, blue Earth, cyan radio-data arcs, transparent trilateration shells, amber receiver-clock offset, and restrained scientific visualization style.
- Signals travel from satellites toward Earth or the receiver only; they are abstract radio-data visuals, not laser beams.
- Shot 005 permits only the minimal technical label `pseudorange` if Flow renders it legibly. All other clips avoid text, labels, captions, logos, watermarks, and UI overlays.
- Shots 006–007 preserve the sphere, circle, and exactly-two-point geometry without implying that three satellites alone correct receiver-clock bias.
- Shot 008 shows the fourth measurement resolving the receiver clock offset and the three-dimensional position; it does not depict the phone as having an atomic clock.
- Add the approved narration and existing narration timing during final editing. These generation files contain no audio.
