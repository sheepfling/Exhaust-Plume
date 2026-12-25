# Black Brant Figure 8 measured-spectrum shape supplement v1

This isolated supplement contains a digitization of the **measured red DRDC curve** in Figure 8, its source crop, a trace overlay, provenance and uncertainty metadata, and the replay script. It does not modify or bundle the Version 8 corpus or the original 51 spectral-image frames.

## Source and attribution

V. Rialland, A. Guy, D. Gueyffier, P. Perez, A. Roblin, and T. Smithson, “Infrared signature modelling of a rocket jet plume – comparison with flight measurements,” *Journal of Physics: Conference Series 676 (2016) 012020*. [Article DOI](https://doi.org/10.1088/1742-6596/676/1/012020). The article is licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Required attribution: “Adapted from V. Rialland, A. Guy, D. Gueyffier, P. Perez, A. Roblin, and T. Smithson, ‘Infrared signature modelling of a rocket jet plume – comparison with flight measurements,’ Journal of Physics: Conference Series 676 (2016) 012020, https://doi.org/10.1088/1742-6596/676/1/012020, licensed under CC BY 3.0. Figure 8 curve digitized and peak normalized; no absolute ordinate values were available.”

The source is Figure 8, PDF page 11 (printed page 10), for the stated 7.9 km case. The plotted measurement is apparent spectral intensity as seen by the sensor, over 1900–5000 cm⁻¹. The paper gives 4 cm⁻¹ measurement resolution and 5 cm⁻¹ calculation resolution. The recovered case-definition member records an observer slant distance of 14,221 m and aspect angle of 112.4°.

## Data meaning

`data/black_brant_figure8_measured_shape.csv` contains 1284 vector-curve vertices. `wavenumber_cm_inverse` preserves the source axis; `wavelength_um_derived` is calculated as 10,000 divided by wavenumber. The ordinate is normalized to a peak value of 1. The plot does not provide numeric ordinate ticks, so this file contains **no absolute radiometric quantity**. Duplicate wavenumbers are retained where the source polyline contains vertical segments. The vertices represent a traced figure curve, not independent raw 4 cm⁻¹ measurement bins.

Uncertainty columns give conservative figure-trace bounds derived from half the vector line width and the plot calibration. They do not include instrument, atmospheric, or experiment uncertainty. The full extraction details and limitations are in `data/black_brant_figure8_digitization_metadata.json`.

## Reproduction

Requires Python 3, Pillow, and Poppler `pdftocairo`. Run:

```sh
python3 scripts/digitize_primary_black_brant_2016.py \
  --pdf /path/to/black_brant_2016_012020.pdf \
  --output-dir /path/to/black_brant_1997_ir_primary_v1
```

The script verifies the primary PDF SHA-256, extracts the vector page with `pdftocairo`, identifies the plot axes and red measured-curve path, peak-normalizes the curve, and writes a deterministic ZIP bundle. `checksums.sha256` records hashes for every other packaged content file; the checksum manifest and ZIP are excluded.

## Validation scope

This is shape-level evidence only. Any provider comparison must first map the source to the same atmospheric path, line of sight, spectral response/resolution, and instrument processing. This figure cannot establish absolute spectral intensity, temporal response, resolved per-ray radiance, or FPA pixel response.
