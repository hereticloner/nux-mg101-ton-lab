# Preview assets

Amp models, cabinet IRs and DI takes are the demo library from the MIT-licensed
[`tone-3000/neural-amp-modeler-wasm`](https://github.com/tone-3000/neural-amp-modeler-wasm)
repository (`ui/public/`). They are bundled here so the preview does not depend on
GitHub at play time.

- Models: Fender Deluxe Reverb, Marshall JCM800, Vox AC10, Dumble ODS, Ampeg V-2,
  EVH 5153 (contributed by @pippress), Roland JC-120.
- Cab IRs: Mesa 412 OS, Celestion G12 Vintage, Eminence Governor, Ampeg 8x10.
- DI takes: Fast Thrash, Jazz Hop and Hammer Lead (contributed by @pippress);
  Power Guitar (`crunch.di`, 27.56 sn).
- Reverb IRs `plate.ir` and `spring.ir` are the demo files `ui/public/irs/plate.wav`
  and `ui/public/irs/spring.wav` from the same MIT-licensed repository, renamed to
  `.ir` (48 kHz; plate stereo 2.29 sn, spring mono 3.00 sn).

`room.ir` (1.2 s) and `hall.ir` (3.8 s) are synthetic: deterministic 48 kHz stereo
WAVs produced by `reverbs/generate.py` (seeded PRNG, early-reflection taps plus
exponentially damped noise; hall has fewer/later taps and a longer decay).

These captures are **not** NUX MG-101 models; they are the closest of the demo
captures. The preview now approximates the full MG-101 chain — gate, compressor,
EFX, amp, cabinet, EQ, modulation, delay and reverb — using Web Audio (plus NAM
for the amp and convolution IRs for the cabinet/reverb). The effects and EQ are
approximations of the MG-101 blocks, not the MG-101's own DSP.

The IR/DI files intentionally use `.ir` and `.di` instead of `.wav`: Internet
Download Manager's browser integration intercepts `.wav` fetches and returns an
empty response (204), which breaks `decodeAudioData`. The bytes are still standard
48 kHz WAV.
