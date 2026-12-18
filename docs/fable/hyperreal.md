# Hyperreal / "portal" tricks
Where each step runs: R = render (Cycles), C = compositor, P = player (WebGL/WKWebView).

## 0. Viewpoint geometry: the biggest portal lever (R)
- **Match the camera FOV to the angle the screen covers at the eye.** Wrong viewing distance for the focal length distorts perceived depth (Cooper, Piazza & Banks 2012, JoV 12(5):8, https://pmc.ncbi.nlm.nih.gov/articles/3440305). Viewers only partly compensate (Vangorp 2013, https://pmc.ncbi.nlm.nih.gov/articles/PMC3833453).
  - The screen is 32.7x21.1 cm at 50 cm, so hFOV = 2·atan(16.35/50) = 36.2° and vFOV = 23.8°. That is **~55 mm on a 36 mm sensor**.
  - Put the horizon at screen centre. Use shift-lens (`shift_y`) and do not tilt, so verticals stay straight, as Estes does.
- **Hide the screen's flatness.** When disparity, vergence and parallax cues are removed, pictures gain the "plastic effect", a strong illusory depth (Wijntjes 2017, https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5405891/). So:
  - nothing on top of the wallpaper;
  - a dark interior frame that runs into the dark bezel;
  - no pixel texture.

## 1. Painter tricks
- **Infinite DoF** (pinhole or f/22). Reads as real for a portal, because a real window has no DoF and the eye refocuses. Bokeh says "photo".
- **Clean, noise-free surfaces.** Use OIDN with albedo/normal passes. Keep the micro-texture: plastic-smooth surfaces look CG.
- **Pushed specular highlights.** These look real only if they line up with the shading (§4).
- **Local contrast ("clarity").** Mild is real. Strong produces halos and the CG HDR look. Trentacoste et al. 2012 (https://www.cl.cam.ac.uk/~rkm38/pdfs/trentacoste12countershading.pdf) mapped where enhancement becomes artifact.
- **Avoid over-saturation.** It reads as CG or painterly.

## 2. Depth cues
- **Atmospheric perspective** (R volume, or C from the Mist/Z pass).
  - Formula: `L = L0·e^(−βd) + L_air·(1−e^(−βd))`, with β ≈ 3.9/visibility, about 3–8e-5 m⁻¹ for the Alps.
  - Sample a warm `L_air` from the sky near the sun.
  - The hill layers must step down in contrast. This is the strongest distance cue in the view.
- **Occlusion, relative size and texture gradients** (R). Overlap a deep window reveal, mullions and near objects with the landscape.
- **Vignette.** A physical cos⁴/shadow falloff reads as an aperture. A radial post vignette reads "photo".
- **Motion parallax** (P). Off-axis frustum as in Johnny Lee's 2007 demo (https://www.microsoft.com/applied-sciences/projects/vr-displays-using-the-wiimote).
  - It needs the depth pass turned into 3–5 layer cards with overscan.
  - Webcam tracking needs camera permission and keeps the **green LED on**. Reject it.
  - Instead, use a ≤0.3° idle drift of the far layers vs. the frame on a ~60 s sine.
- **Glare illusion** (C/P). Yoshida et al., APGV 2008 (https://www.cl.cam.ac.uk/~rkm38/pdfs/yoshida08bgi.pdf): a Gaussian halo raises perceived brightness **20–35%**, matching a true eye PSF.
  - Formula: `I' = I + k·G_σ*max(I−T,0)`, with σ 1–3° (77–230 px), k ≈ 0.05–0.15. Use a Kawase/dual-filter pyramid.
  - The temporal glare model (Ritschel 2009, https://resources.mpi-inf.mpg.de/hdr/TemporalGlare) adds flicker. Keep it very subtle. Hexagonal ghosts and starbursts are CG/camera tells.
- **Countershading / Cornsweet** (C). Krawczyk 2007 (https://resources.mpi-inf.mpg.de/hdr/cshading).
  - Formula: `L' = L + α(L − G_σ*L)`, applied only on edges whose contrast the tonemap lost (sunlit window edges, backlit frame).
  - Visible halos look CG.

## 3. Display
- **EDR** (P). Safari 26 (https://developer.apple.com/documentation/safari-release-notes/safari-26-release-notes.md) adds HDR images and HDR **WebGPU** canvas (`toneMapping:{mode:'extended'}`).
  - WebGL is not covered (https://bugs.webkit.org/show_bug.cgi?id=272702), and a macOS gap was reported before release.
  - The MBA has only modest EDR headroom, and only below max brightness. A gain-map HDR `<img>` may be the simpler path.
  - Verify on the device.
- **White point** (P). True Tone/Night Shift apply system-wide, so leave them alone. Grade whites slightly warm.
- **Contrast sensitivity function** (C). At 224 ppi and 50 cm you get ~77 px/deg (Nyquist ~38 cpd). Peak sensitivity is at 3–5 cpd, a period of ~15–25 px.
  - Apply clarity at σ 4–12 px.
  - 1 px sharpening is barely visible.
- **Banding** (C/P). Use 10-bit AVIF/HEIC, plus TPDF or blue-noise dither: `q = floor(255x + n_tpdf + 0.5)`.
  - **Re-dither after the play-time crossfade**, because blending two 8-bit frames bands again.

## 4. Material cues
- **Skewness → gloss.** Positively skewed luminance and sub-band histograms look glossier and darker (Motoyoshi et al. 2007, Nature 447:206, https://www.nature.com/articles/nature05724).
- **But skew alone fails.** Highlights read as gloss only when they agree with the shading in position and orientation (Kim, Marlow & Anderson 2011, JoV 11(9):4, https://pmc.ncbi.nlm.nih.gov/articles/PMC4014396). Otherwise they look like white paint blobs.
  - **Never paint highlights or skew curves in post.** Raise the specular in the shader (R).
- **Imperfections** (R). Fractal (1/f) roughness variation of ±10–20%, dust masked by normal·up, curvature-based edge wear, 1–3 mm bevels, faint streaks on the glass.
- **Subsurface scattering** (R). Backlit leaves, curtains and paper glowing is a strong realism cue at sun elevation ~5°.

## 5. Realism studies and tells
- Fan/Shen et al., TPAMI 2018 "Image Visual Realism" (https://ncript.comp.nus.edu.sg/site/ncript-top/visualrealism/index.php): realism tracks colour naturalness, consistent lighting, texture detail and lack of over-smoothness.
- Avoid these tells:
  - repetition or symmetry;
  - razor edges;
  - black shadows;
  - an over-saturated sunset;
  - clipped highlights with no glare;
  - halos;
  - lens flares.
- Use AgX tonemapping, which desaturates highlights naturally.

## Recommended stack
1. **R:** 55 mm-equivalent camera, centred horizon, shift-lens, pinhole DoF, haze volume, imperfection shaders, SSS.
2. **C:** AgX, clarity at σ 4–12 px, edge-limited countershading, Gaussian-pyramid sun glare (k ≈ 0.1), 10-bit export.
3. **P:** dither after the crossfade, optional EDR image, optional ≤0.3° layered drift, no webcam.
