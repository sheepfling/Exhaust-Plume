# RW-IGE-001 primary-source digitization candidate v1

This isolated supplement contains only the Figure 10 velocity-profile member, its provenance/uncertainty metadata, the derived peak table, and the primary figure raster extracted from the NASA report. It does not contain the wider Version 8 archive or any of its other members.

Source: P. E. Tanner et al., “Experimental Investigation of Rotorcraft Outwash in Ground Effect,” NASA/TM-2016-219008, Figure 10, printed page 19. [NASA NTRS record](https://ntrs.nasa.gov/citations/20160006428); [official report PDF](https://ntrs.nasa.gov/api/citations/20160006428/downloads/20160006428.pdf). The record reports Public Use Permitted; the report states it is a U.S. Government work not subject to copyright protection in the U.S. Preserve this citation and the evidence limitations with redistributed copies.

The CSV contains 355 plotted-marker records (353 detected markers and two special cases: one left-axis-censored marker represented at its plotted lower bound, plus one occluded black marker reconstructed from neighboring primary-source points). The exact quality flag counts are in the metadata. These are figure digitizations, not raw data. The quoted uncertainty covers digitization only and does not combine experimental instrument uncertainty. Ground-pressure profiles remain absent.

The peak table reports maxima among the plotted marker samples only, not continuous extrema. The report prose summarizes peaks at r/R=1.7-1.8 independent of rotor height, while the z/R=2.09 Figure 10 sampled maximum is at r/R=1.5; this apparent source figure/prose discrepancy remains unresolved and must be retained as a limitation.

To reproduce, extract the embedded Figure 10 image from PDF page 19 with Poppler `pdfimages -f 19 -l 19 -png REPORT.pdf figure10`; then run this script with `--pdf REPORT.pdf --figure-image figure10-000.png --output-dir OUTPUT_DIR`. The script checks both source hashes.

The ZIP bundle uses stored entries and normalized timestamps/permissions so identical inputs reproduce the same archive bytes.

Primary report PDF SHA-256: `00b2e9dcb1fcf09f8961205a0b708085fb6d423077ce7fcabd81eba881f09d21`. Extracted Figure 10 raster SHA-256: `34ce1019683c4771a1b7d1f057789f93be348c327038f4529ccdcc8073ab3889`.
