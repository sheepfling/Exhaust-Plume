# Validation source rights audit v1

Audit date: 2026-12-15

Scope: the 17 external measurement-source records in Version 8's
`data/source_manifest.csv`, plus source candidates explicitly identified as
outside Version 8. The two project-artifact records are internal architecture
inputs, not measurement sources, and are tracked separately.

This is a provenance and release-engineering record, not legal advice. Public
access, repository deposit, and permission for one stated use do not by
themselves grant a blanket license for every archive member or derived
digitization. Rights for a source article do not cover material identified in
its credit lines as belonging to a third party. Do not redistribute source
PDFs or the combined Version 8/alignment archives until every included member
and derived asset has an applicable reuse disposition.

## Status key

- **Source terms recorded**: an official source record states public use is
  permitted, or the article itself identifies a Creative Commons license.
  Check for member-level third-party material before packaging derived data.
- **Pending**: access or open-access status is visible, but the applicable
  document-level redistribution/adaptation terms have not been verified.
- **Restricted pending terms**: the record expressly identifies possible
  protected material, or data access is limited to a stated validation
  context; obtain and record the applicable terms before redistribution.

## External measurement sources

| Source ID | Source-specific evidence | Disposition for this corpus |
| --- | --- | --- |
| `nasa_army_rotor_ige_2015` | [NASA NTRS record](https://ntrs.nasa.gov/citations/20160006428) reports Public Use Permitted. The [official report PDF](https://ntrs.nasa.gov/api/citations/20160006428/downloads/20160006428.pdf) identifies itself as a U.S. Government work not subject to U.S. copyright protection and labels Figure 10 on printed page 19. A primary-source supplement is now prepared from that figure. The unchanged Version 8 CSV remains digitized from a 2025 secondary reproduction; its record-specific reuse terms remain unverified. | **Primary supplement checked; legacy Version 8 member pending.** Use the isolated primary-source supplement with its attribution and limitations. Do not silently relabel the Version 8 member or treat the wider archive as cleared. The secondary license need not be resolved to use the primary-derived replacement. |
| `faa_evtol_dwow_2024` | [ROSA P item](https://rosap.ntl.bts.gov/view/dot/79065) identifies contractor authors and FAA contributors. NTL says deposited resources are public domain and/or have permission for free web access; that repository permission is not itself a downstream reuse license ([NTL rights policy](https://rosap.ntl.bts.gov/About)). | **Pending.** Record the report's document-level reuse terms or obtain permission covering the tabular transcriptions and redistributed derivatives. |
| `dlr_hart_ii` | [DLR workshop page](https://www.dlr.de/en/site/hart-ii/about-hart-ii/hart-ii-international-workshop) says parts of the database were opened worldwide to industry and academia for code validation. The [PIV download page](https://www.dlr.de/en/site/hart-ii/workshop-data-overview/piv-maps) gives access but no reuse license. | **Restricted pending terms.** Confirm the applicable data-use agreement and whether redistributed copies or derived benchmark data are allowed. |
| `black_brant_1997_ir` | The IOP publisher's [article record](https://doi.org/10.1088/1742-6596/676/1/012020) states that content may be used under CC BY 3.0 and requires attribution to the authors, title, journal citation, and DOI. Version 8 contains one transcribed case-definition JSON; it does not contain source figures, digitized curves, or the original 51 spectral-image frames. The inspected 13-page article PDF has SHA-256 `8228e34a7f8082307b3f4fe3a6fce3735aa2195a7d04bcc9b2769fcf3885a7f4`. The isolated [Figure 8 shape supplement](supplements/black_brant_1997_ir_primary_v1.zip) has SHA-256 `e7b03904e0d93006d734de39c2f321f469f568975e88da82191037fee706efd9`. | **Case-definition member and separate Figure 8 shape supplement covered under CC BY 3.0.** Preserve full article attribution and identify case parameters as transcribed. The supplement is a peak-normalized vector-curve digitization with source/crop provenance and digitization bounds. The original frames remain uncollected; the figure lacks numeric y-axis ticks and cannot establish absolute spectral radiance. |
| `nasa_cr_150348` | [NASA NTRS record](https://ntrs.nasa.gov/citations/19770021268) states “Work of the US Gov. Public Use Permitted.” The official PDF was retrieved and inspected on 2026-11-16; SHA-256 `11e23b0cac42b9315992cd01ced94af159c8b068ae4e1f9018fcf64d65dac8e3`, 25,223,032 bytes, 296 pages. | **Source terms recorded; payload incomplete for the advertised digital histories.** The delivered scan ends in Appendix B although its contents and prose describe Appendix C digital time histories. The summary tables and plotted histories are present. Review any selected transcriptions and third-party credits before intake; do not represent the missing Appendix C as acquired. |
| `x34_fastrac_plume_2000` | [NASA NTRS record](https://ntrs.nasa.gov/citations/20000044344) and its [official report PDF](https://ntrs.nasa.gov/api/citations/20000044344/downloads/20000044344.pdf) identify NASA/TP-2000-210075 as Public Use Permitted. The corpus uses only one direct abstract transcription and unit conversion, not report figures. | **One member checked for use.** `data/rp_fastrac_001_optical_summary.csv` is covered by the report's public-use status; preserve the source citation and its model/evidence caveats. Other report figures and the pending radial-zone extraction are not included in this disposition. |
| `nasa_rocketdyne_zone_radiometry_1965` | [NASA NTRS record](https://ntrs.nasa.gov/citations/19660003875) for NASA-CR-68540, R-6288, states “Work of the US Gov. Public Use Permitted.” The [official report PDF](https://ntrs.nasa.gov/api/citations/19660003875/downloads/19660003875.pdf) contains the zone-radiometry method and Figures 22–24. | **Screened source; no digitized measurements admitted.** The report publishes radial spectral-radiance reductions for LO2/RP-1 model-engine firings. Record figure/page provenance and retain the LTE, radial-symmetry, instrument-response, and uncertainty limitations before any derived data are used. |
| `artemis_i_plume_radiation` | [NASA NTRS record](https://ntrs.nasa.gov/citations/20240009400) states “Public Use Permitted.” The official TFAWS presentation was retrieved and inspected on 2026-11-16; SHA-256 `fd5a017f364fe79f9a42fe51437cfecdd1c984d48690e4bb06ac7b1699334eef`, 24 slides. Its reader notice says absolute plot values were removed because SLS details are CUI. | **Public source; quantitative comparison not eligible from this presentation.** It reports 21 working radiometers and shows plume-radiation comparisons, but the plotted axes lack absolute values and usable time ticks. The presentation also identifies filtering, clipping, line-of-sight/FOV, and contamination limits. These are sensor-space heating traces, not spectral source-radiance values or detector pixels. Use only as qualitative context unless calibrated, unredacted measurements and exact sensor geometry/response are separately obtained. |
| `nasa_psi_vacuum` | [NASA NTRS record](https://ntrs.nasa.gov/citations/20230016572) states “Portions of document may include copyright protected material.” | **Restricted pending terms.** Identify protected portions and exclude them or record permissions before publishing derived figure data. |
| `dlr_emap_srm_particles_2019` | [DLR eLib record](https://elib.dlr.de/133855/) says Open Access: Yes, Gold Open Access: No; it does not identify the article's reuse license. | **Pending.** Inspect the proceedings paper and figure/table notices for document-level terms. |
| `dlr_emap_srm_characterization_2020` | The [Springer article](https://link.springer.com/article/10.1007/s12567-020-00338-0) and [DLR-hosted article PDF](https://elib.dlr.de/140060/1/Saile2020_Article_CharacterizationOfSRMPlumesWit.pdf) state CC BY 4.0 and say third-party material may be excluded by credit line. The source PDF and corpus table captions were checked against the actual extracted members below. | **Used table/prose members checked under CC BY 4.0.** Attribute Saile et al., the article, DOI, and license; identify the transcriptions as adapted and preserve the source's stated inconsistencies. This disposition covers the listed data members only, not the source PDF or other article figures. |
| `dlr_emap_srm_particles_final_2020` | The [DLR eLib record](https://elib.dlr.de/136747/) identifies the AIAA paper, DOI 10.2514/6.2020-3932, and says Open Access: Yes, Gold Open Access: No. The [DLR-hosted paper PDF](https://elib.dlr.de/136747/1/Maggi_2020_Experiments%20for%20collection%20and%20characterization%20of%20particles.PDF) has no text-extractable copyright or license notice. AIAA's [rights and permissions policy](https://aiaa.org/publications/publish-with-aiaa/rights-and-permissions/) says reuse depends on the applicable copyright terms and that reprinting material requires permission from the copyright holder. | **Pending.** Open-access status and repository availability do not establish permission for the three particle-data members listed below. Obtain source-specific permission or another explicit reuse grant before redistribution. |
| `dlr_retalt_hot_combustion_2024` | The [DLR eLib record](https://elib.dlr.de/205755/) says Open Access: Yes, Gold Open Access: No. The PDF identifies “Copyright © 2024 by DLR e.V.” and no reuse license was found. | **Pending.** Obtain or verify reuse permission for digitized figures and tables. |
| `bsuv2_high_altitude_uv_1991` | The [EUCASS paper](https://www.eucass.eu/doi/EUCASS2017-441.pdf) is publicly downloadable; the corpus manifest contains no document-level license, and no reuse terms have been verified. | **Pending.** Check the paper's copyright/license notice and figure credits before redistributing experimental-marker digitizations. |
| `dowling_round_jets_v1` | [Dowling, Caltech thesis (1988)](https://thesis.caltech.edu/2571/) and [Dowling and Dimotakis (1990)](https://authors.library.caltech.edu/records/k8vsy-53167). The [registered comparison](supplements/dowling_round_jets_v1/README.md) uses reported physical inputs, scalar fit coefficients and an approximate normalized half-radius. | **No redistribution of publications or plots.** The diagnostic includes source digests, measurement definitions, calculated model values and aggregate errors. No source PDF, image, original table or extracted trace is included. |
| `mercier_sonic_spacing_v1` | [Article](https://doi.org/10.1017/jfm.2017.336) in the [Lyon archive](https://bibliotheque.ec-lyon.fr/documents/TH_T2607_bmercier.pdf), PDF pages 126 and 143. | **Pending.** Retain the calculation settings, solver predictions and aggregate errors. Read the source locally for rescoring. Exclude the PDF, source tables and measured spacing series. |
| `andre_underexpanded_jet_2011` | The [conference paper PDF](https://acoustique.ec-lyon.fr/publi/andre_issw11.pdf) is publicly hosted; no reuse license has been recorded. | **Pending.** Verify paper and figure reuse terms for the profile-marker digitizations. |
| `dlr_emap_overview_2019` | The [DLR eLib record](https://elib.dlr.de/129440/) reports Open Access: Yes, Gold Open Access: No, without reuse terms. The [coauthor institution's repository record](https://re.public.polimi.it/handle/11311/1111968) marks its copy restricted and states that documents are copyrighted with all rights reserved unless otherwise indicated. Text search of the [DLR-hosted PDF](https://elib.dlr.de/129440/1/FAR2019_Saile_OverviewToESAEMAP_maxRes.pdf) found no copyright, license, or permission statement. | **Pending; hold listed excerpts and derived traces from redistribution.** Obtain reuse terms and reconcile the corpus source URL before regenerating. Exact corpus members are listed below. |
| `dlr_hotflow_piv_2026` | The [DLR-hosted article PDF](https://elib.dlr.de/222882/2/Saile_et_al-2026-Experiments_in_Fluids.pdf) states CC BY 4.0, including images and third-party material unless separately credited. It says no datasets were generated or analyzed. The corpus uses Table 1, prose, and Figure 19-1/2; the relevant captions/source pages contain no separate third-party credit notice. | **Used table/prose/figure members checked under CC BY 4.0.** Attribute Saile et al., the article, DOI, and license; identify the frequency and time-history records as direct transcriptions/digitizations, not raw data. Exact members are listed below. |
| `nps_alsi_plume_signature_1994` | The thesis identifies itself as approved for public release, distribution unlimited; this is a distribution statement, not a reuse license ([thesis](https://hdl.handle.net/10945/28309)). | **Pending.** Verify the thesis's copyright/reuse terms before redistributing extracted tables or plot data. |

## Additional screened source candidate (outside Version 8)

| Source ID | Source-specific evidence | Disposition |
| --- | --- | --- |
| `nasa_tn_d2327_free_jet_1964` | NASA TN D-2327, “Comparisons of Experimental Free-Jet Boundaries with Theoretical Results Obtained with the Method of Characteristics,” is marked Public Use Permitted on the [NASA NTRS record](https://ntrs.nasa.gov/citations/19640013118), which links the [official report PDF](https://ntrs.nasa.gov/api/citations/19640013118/downloads/19640013118.pdf). The report contains Mach-2.22 contoured-nozzle geometry, schlieren figures with theoretical boundary/internal-shock overlays, and Figure 15(b)'s Riemann-wave axial-location plot. | **Source terms recorded; no derived figure data admitted.** The official PDF was acquired and Figure 15(b) was inspected; a scanned-page crop and preliminary marker detector were used only for feasibility review and remain outside the repository. Figure credits/attribution and derivative scope must be retained in any future supplement. Any derivative must be labeled plot/image-digitized with calibration, uncertainty, and source-page lineage. Scope is candidate geometry/shock-location evidence only; this does not establish a complete flow field or Signature/FPA evidence. |
| `gasl_nop_rocket_optical_2001` | The [GASL TR No. 387 report](https://www.ibb.ch/publication/N2O/a393448.pdf), *The Nitrous Oxide – Propane Rocket Engine*, is dated 2001-08-16 and marked “Approved for Public Release; Distribution is Unlimited.” Its optical-measurement section reports MWIR/LWIR imagers and spectrometers used during a 2001-03-27 rocket test series. | **Acquisition lead; no raw array payload or member-level reuse review.** The report describes blackbody calibration and includes selected imagery, but the raw calibrated image arrays and calibration records have not been acquired or identified in the public report payload. Treat the distribution statement as distinct from permission to redistribute selected figures or derived data. Preserve source attribution and complete a member-specific reuse review before preparing a supplement. This source is outside Version 8 and does not change any validation status. |
| `nasa_ames_apu_ir_survey_1996` | The official [NASA NTRS record](https://ntrs.nasa.gov/citations/19960015541) identifies NASA-TM-110382 as Public and states “Work of the US Gov. Public Use Permitted.” The [report PDF](https://ntrs.nasa.gov/api/citations/19960015541/downloads/19960015541.pdf) describes measured MWB, filtered-MWB, and LWB images from an axisymmetric APU exhaust survey. It says over 130 image files were stored on magnetic media and that electronic image and flow data may be obtained by contacting NASA Ames. | **Candidate source; payload not acquired.** The report's selected image figures and methods are publicly accessible, but the raw electronic image files are not attached to the NTRS PDF. Do not create a quantitative pixel supplement from the plotted figures without an explicit digitization protocol and its resulting scope limits. The Agema 880 is a scanning camera, not an FPA; its four-field interlaced frame and timing must be modeled. This candidate does not change the separate FPA measurement blocker and is not one of the 17 Version 8 sources. |
| `airis_lab_flame_hyperspectral_2001` | The [NASA NTRS record and preprint](https://ntrs.nasa.gov/archive/nasa/casi.ntrs.nasa.gov/20020025450.pdf) state Public Use Permitted and describe spectrally scanned 3.7–5.0 μm images from a laboratory CH4/air flame/exhaust scene using a 128×128 InSb FPA, 0.043 μm spectral resolution, and 1 mm spatial resolution. | **Scoped FPA acquisition lead; no calibrated cube or calibration payload linked.** The NTRS record links the preprint PDF but no raw image cubes or detector-calibration files. The reported scene is not established as a rocket plume. Use only for a separately scoped measurement-chain study if the original image cubes, spectral scan timing/response, exposure, and radiometric calibration can be obtained. It does not qualify a rocket Signature source or close the FPA observation gate. |
| `afit_telops_hypercam_sr30_2009` | The [AFIT Scholar record](https://scholar.afit.edu/facpub/3512/) identifies the 2009 SPIE conference paper and says SPIE copyright applies and the full paper is available from SPIE by subscription or purchase. A screened [RTO-MP-SET-151 report copy](https://artefacts-discovery.researcher.life/full_text_files/DA-2/9e/9e4a3cc7d0373621abbf94ba266b2b09/full_text/V2ioEJVqxmxGHtx3w_HZYbTlkyVHomyd_9_IN6b57x0%3D.pdf) is marked approved for public release/distribution unlimited. It describes a Telops Hyper-Cam with a 320×256, 14-bit InSb FPA and SR-30 turbojet measurements using a 200×64 pixel window, 50 μs integration, 1 cm⁻¹ resolution, and pre/post blackbody calibration. | **Acquisition lead; no observation payload or reuse clearance.** The report presents normalized/cropped figure panels and raw uncalibrated spectra, not the raw calibrated image/interferogram cubes or calibration records. Public-release marking does not resolve reuse rights for derived figure data; the AFIT record identifies SPIE copyright. Do not digitize the figure as detector counts or calibrated radiance. Seek the original cubes and calibration package with reuse terms. The SR-30 is a turbojet, so any recovered data could support a scoped FPA measurement-chain check but not rocket-plume flow or Signature acceptance. It does not change the FPA observation blocker or Version 8 manifest. |
| `nasa_eggers_axisymmetric_jet_1966` | The [NASA NTRS record](https://ntrs.nasa.gov/citations/19660027743) reports “Work of the US Gov. Public Use Permitted.” The [NASA Glenn validation page](https://www.grc.nasa.gov/WWW/wind/valid/axinoz/axinoz.html) links the ASCII axial and radial velocity/density tables and describes their reduction assumptions. The data-only subset is [`nasa_eggers_mach222_axisymmetric_v1.zip`](supplements/nasa_eggers_mach222_axisymmetric_v1.zip); its SHA-256 and member hashes are in [`nasa_eggers_mach222_validation_candidate_v1.json`](nasa_eggers_mach222_validation_candidate_v1.json). | **Scoped source data staged under the NTRS public-use notice.** See the [air-jet diagnostic](supplements/full_plume_mixing_v1/README.md). The subset excludes the NASA report PDF and figures. Preserve attribution to Eggers, NASA TN D-3601, and the NTRS record. The tabulated profile is turbulent-jet velocity/density evidence under stated reduction assumptions, not a complete supersonic nozzle-exit state, rocket Signature source, or FPA observation. |
| `nasa_thx5_supersonic_jets_2020` | [NASA NTRS record 20205007269](https://ntrs.nasa.gov/citations/20205007269) reports Public distribution and Public Use Permitted and links the THX5 data ZIP. The selected SMC020/setpoint-2001 subset is packaged at [`nasa_thx5_smc020_2001_v1.zip`](supplements/nasa_thx5_smc020_2001_v1.zip); its SHA-256 and each original member digest are in [`nasa_thx5_mach2_2001_validation_v1.json`](nasa_thx5_mach2_2001_validation_v1.json). | **Data-only subset staged under the NTRS record's public-use notice.** See the [air-jet diagnostic](supplements/full_plume_mixing_v1/README.md). The package excludes the NASA/TM PDF and figures, whose preprint notice is separate. It supports only scoped supersonic air-jet flow comparisons. It does not supply a complete nozzle-exit radial thermodynamic state, admit an Exhaust-Plume source, or support rocket Signature/FPA claims. Preserve the record citation and member hashes; review any additional archive member independently before redistribution. |
| `zaman_round_jets_v1` | [NASA NTRS 20000002813](https://ntrs.nasa.gov/citations/20000002813) lists public distribution and U.S. Government work with public use permitted. The [reading protocol](supplements/zaman_round_jets_v1/protocol.json) identifies the source PDF, three scans and the plotted symbols in figures 4–6 and 8. | Retain the numerical reductions, attribution and extraction code. The source file and scans stay external. |
| `su_mungal_crosswind_v1` | The [Stanford CTR report](https://web.stanford.edu/group/ctr/ResBriefs99/su.pdf#page=6) is publicly accessible. No reuse grant is assumed. The [procedure](supplements/su_mungal_crosswind_v1/README.md) explains the readings from figures 4 and 5. | Keep only the numerical observations and derived analysis with provenance. Exclude the article, plots and image files. |
| `nasa_tp_1506_crosswind_1979` | [Fearn and Weston, NASA TP-1506](https://ntrs.nasa.gov/citations/19790024329) has a public-use notice for U.S. Government work. Table II gives the observed trajectory and velocity of an air jet entering a crosswind. | The [16 transcribed observations](supplements/nasa_tp_1506_crosswind_v1/README.md) are limited to perpendicular injection. Retain attribution and the protocol digests. Only the near-field air-jet diagnostic is in scope. |
| `nasa_tm_20210024918_trajectory` | [Schindler, Castner and Zaman, NASA/TM-20210024918](https://ntrs.nasa.gov/citations/20210024918) has a public distribution record and a use notice referring to use by or on behalf of the U.S. Government. | The [trajectory diagnostic](supplements/nasa_tm_20210024918_trajectory_v1/README.md) contains derived numeric coordinates and attribution. No source PDF, plot artwork or report text is included. No general redistribution permission for the report is inferred. Restrict the diagnostic to comparison with the measured trajectory. |
| `nasa_tm_84521_shock_static_pressure_1982` | Norum and Seiner, NASA-TM-84521, [NASA NTRS record](https://ntrs.nasa.gov/citations/19820025274) and [official report PDF](https://ntrs.nasa.gov/api/citations/19820025274/downloads/19820025274.pdf). The record states Public Use Permitted and identifies the report as U.S. Government work. Appendix A contains mean static-pressure plots for three contoured dry-air nozzles, including Mach 2.0 no-tab centerline surveys. | **Public-use source and plot-digitized candidate staged.** The original indexed probe array is not linked. The selected Appendix A Mach-2 beta-2 centerline curve, cropped page, profile, extrema, source/PDF/crop digests, axis calibration, and uncertainty notes are in [`nasa_tm_84521_mach2_beta2_centerline_v1`](supplements/nasa_tm_84521_mach2_beta2_centerline_v1/README.md). The [seven pressure settings](supplements/nasa_tm_84521_mach2_series_v1/README.md) use the same report and retain scan digests and axis checks. All measurements are plot-digitized and lack raw probe indices and exact shock-front coordinates. The one-case basic-solver comparison remains diagnostic-only and is not a held-out or accepted provider comparison. Scope is axial static-pressure profile and pressure-extrema spacing for the matching cold-air nozzle cases only; no complete 2-D field, rocket plume, Signature, ray-transfer, or FPA claim. |
| `nasa_cr_1999_209842_rectangular_nozzle_exit_survey` | The [NASA NTRS record](https://ntrs.nasa.gov/citations/20000013718) reports Public Use Permitted and links NASA/CR-1999-209842, *Effects of Jet Swirl on Mixing of a Light Gas Jet in a Supersonic Airstream*. The report describes saved per-position probe readings, but the NTRS record links the report PDF only; Appendix A presents shifted pitot and cone-pressure plots, not a numerical exit-profile file. No figure-derived data have been extracted into the repository. | **Screened acquisition lead; no profile payload admitted.** Public-use status is recorded for the source report. A derivative requires traceable source points, explicit plot offsets and wall-probe limits, uncertainty, and sufficient local thermodynamic state; review third-party credits before packaging. This is wind-tunnel duct-flow evidence, not rocket-plume, Signature, ray-transfer, or FPA validation. |
| `nasa_wilkes_plif_underexpanded_2006` | The [NASA NTRS record](https://ntrs.nasa.gov/citations/20060004779) for Wilkes, Glass, Danehy, and Nowak, AIAA Paper 2006-0910, *Fluorescence Imaging of Underexpanded Jets and Comparison with CFD*, reports Public Use Permitted. A source-attributed plot-digitization candidate, including figures 9–11 crops, automated marker centers, axis transforms, overlays, and source/PDF/crop/script hashes, is staged in [`nasa_wilkes_plif_features_v1`](supplements/nasa_wilkes_plif_features_v1/README.md), the [reproducible ZIP](supplements/nasa_wilkes_plif_features_v1.zip), and its [candidate manifest](nasa_wilkes_plif_candidate_v1.json). | **Plot-digitized screening candidate; no observations admitted for product acceptance.** The CSV contains 113 panel marker detections, not raw PLIF measurements or 113 unique operating points. Case/Reynolds-number identity, per-point experimental uncertainty, and cross-figure marker correspondence are unavailable; independent held-out comparison is not defined. The planar PLIF image is not path-integrated radiance and does not validate the current supersonic-startline MOC lane, rocket Signature, ray transfer, or FPA. |
| `nasa_inman_plif_run78_2021` | Shurtz and West, *Simulating Underexpanded Plumes in Martian and Lunar Environments*, [NASA NTRS record](https://ntrs.nasa.gov/citations/20210024922) and [paper PDF](https://ntrs.nasa.gov/api/citations/20210024922/downloads/FinalPaper.pdf), uses experimental cases from Jennifer Inman's 2007 dissertation; the [William & Mary repository record](https://scholarworks.wm.edu/etd/1539623513) identifies the dissertation. The NASA NTRS record marks distribution Public, while the record also warns that portions of the paper may include copyright-protected material. The paper reports Run 78 sonic-nozzle PLIF feature metrics and a lower-bound image measurement uncertainty; the original dissertation payload and PLIF image/data assets have not been acquired or rights-reviewed. | **Restricted pending terms; no observations admitted.** Public distribution does not clear the flagged material or the dissertation/image assets for extraction and redistribution. Resolve document- and asset-specific terms first. If cleared, bind the geometry feature operator, source image lineage, uncertainty, sonic-nozzle provider eligibility, and disjoint operating-point split. PLIF is visualization evidence, not Signature/ray/FPA radiometry. |
| `saturn_ib_sa203_ir_spectrum_1972` | NASA CR-61390, *Saturn Base Heating Handbook* ([NTRS record](https://ntrs.nasa.gov/citations/19720023245), [official PDF](https://ntrs.nasa.gov/api/citations/19720023245/downloads/19720023245.pdf)), is marked “Work of the US Gov. Public Use Permitted.” Section 3.5.6 describes SA-203 S-IB infrared plume spectra and Figure 3.5-13, “Spectrum from Outboard Engine Plume at 1,400 Feet.” The handbook cites CCSD TN-AP-67-161 as the report containing the flight-spectra analysis. | **Acquisition lead; no supplement or provider evidence admitted.** The NASA handbook is a secondary source, and the cited Chrysler report has not been located or rights-reviewed. Inspect the plot's units, calibration, spectral response, and source credit before considering a clearly scoped figure digitization. The figure cannot stand in for raw calibrated bins, angular/ray data, detector pixels, or a time series. This source is outside Version 8. |
| `timed_saber_sts112_orbit_04507` | The [NASA/SPDF TIMED/SABER Level 1B archive](https://cdaweb.gsfc.nasa.gov/pub/data/timed/saber/level1b_netCDF/) publicly exposes orbit 04507 and its daily [SHA1SUM](https://cdaweb.gsfc.nasa.gov/pub/data/timed/saber/level1b_netCDF/2002/281/SHA1SUM). The downloaded preliminary Level 1B 02.0 orbit file matched the archive SHA-1 and is recorded in [`nasa_saber_sts112_orbit_04507_signature_candidate_v1.json`](nasa_saber_sts112_orbit_04507_signature_candidate_v1.json). | **Public archive access; asset-specific redistribution terms not reviewed.** The validation screen records a compact source-bound summary, not the raw NetCDF payload. Keep redistribution of raw or derived profile data pending terms review. The observation is a transported upper-atmosphere H2O broadband channel radiance; it is not near-nozzle flow, wavelength-resolved Signature, per-ray radiance, or FPA evidence. No matching model comparison is accepted. |
| `lace_uvpi_rocket_plume_observations_1990_1993` | The [NASA NTRS UVPI record](https://ntrs.nasa.gov/citations/19930019595) and its [workshop paper](https://ntrs.nasa.gov/api/citations/19930019595/downloads/19930019595.pdf) describe radiometrically calibrated rocket-plume imagery and report that processed observations were archived at SDIO data centers. The [NASA NTRS Backgrounds Data Center record](https://ntrs.nasa.gov/citations/19930019625) describes the historical NRL archive and planned remote access for unclassified data. The NRL calibration report copy ([NRL/FR/8105--93-9564](https://citeseerx.ist.psu.edu/document?doi=4647bd24530b90540f2cb5fceff1943bb902bc33&repid=rep1&type=pdf)) lists a 1993 data-copy contact at Backgrounds Data Center Code 7604, NRL, Washington, DC, phone (202) 767-1760. The NRL Nihka report copy ([NRL/FR/8121--93-9537](https://citeseerx.ist.psu.edu/document?doi=f03d7bb4af1a018f1720d6a2713f9f5b03c47ca8&repid=rep1&type=pdf)) is marked approved for public release, distribution unlimited. | **Historical archive route found; current organization/contact, raw image payload, and data-level access/reuse terms remain unverified.** Do not treat the report's public-release marking or 1993 remote-access plan as proof that archived image tapes/frames are obtainable or redistributable. Verify present custody; obtain the original frames and calibration/telemetry package with current terms before creating a corpus supplement or comparison. No product acceptance evidence is admitted. |
| `nasa_plug20_bos_2020` | The [NASA NTRS record](https://ntrs.nasa.gov/citations/20210010291) identifies NASA/TM-20210010291 as Public and states “Work of the US Gov. Public Use Permitted.” Appendix A is configuration STEP CAD, B is acoustic spectra plus per-reading conditions, C is BOS displacement maps, and D is phased-array acoustic TIFFs. The appendix bytes and member-level credits have not been inspected or staged. | **Record-level terms found; appendix assets pending review.** Do not admit or redistribute derived observations until the exact appendix members, credits, units, image scale, and member-level reuse terms are verified. This candidate is outside Version 8 and is not product-acceptance evidence. |
| `nasa_plug20_piv_2022` | The [NASA NTRS record](https://ntrs.nasa.gov/citations/20230006779) for NASA/TM-20230006779 reports Public Use Permitted and links two supplements: nozzle CAD and ASCII PIV velocity fields. The official report describes streamwise/cross-stream fields and their limitations. The supplements and member-level credits have not been inspected or staged. | **Record-level terms found; supplements pending review.** Verify exact member inventory, credits, units, coordinate planes, masks, and any member-specific terms before creating or redistributing derived observations. This is a separate dual-stream Visualization candidate outside Version 8, not product-acceptance evidence. |
| `nasa_wasp_sound_rocket_flight_1966` | NASA-TM-X-1518, *Description and Flight Performance Results of the WASP Sounding Rocket*, [NASA NTRS record](https://ntrs.nasa.gov/citations/19680007625) and [official PDF](https://ntrs.nasa.gov/api/citations/19680007625/downloads/19680007625.pdf). The official record says Public and “Work of the US Gov. Public Use Permitted.” The PDF was downloaded temporarily and hashed on 2026-12-15 (SHA-256 `fe2f4515588d13b1c4420fc8446e9d4be18310026e0df9d68684fabb3b1012fa`); it is not included in the repository. Candidate digitizations of Figures 15 and 17 are in [`nasa_wasp_mission_evolution_v1`](supplements/nasa_wasp_mission_evolution_v1/README.md). | **Source-level terms recorded; selected derived data remain candidate-only.** Figure captions were visually inspected and do not list a separate source. Preserve report attribution and review source/member terms before broader redistribution. The digitized radar curves have no reported measurement uncertainty; the separate 3% telemetry statement does not apply to them. Published plot histories are not raw indexed arrays. The two-stage, 77.7-degree flight is not directly comparable to the current vertical single-stage propagator; no mission or product comparison is admitted. |

## Current release disposition

Within Version 8, seven sources now have source-level terms recorded: four NASA NTRS records,
two CC BY 4.0 DLR articles, and one CC BY 3.0 IOP conference paper. This does
not clear all derived assets from those sources: inspect document-level credit
lines and retain required attribution. The remaining ten external
measurement sources are pending or restricted pending terms. The two
project-artifact records are outside this external measurement-source count.

Keep both content-addressed validation archives outside distributable
packages until the pending items and member-level checks are resolved. Record
the source ID, exact terms, checked document version, relevant member/figure,
attribution text, and final use disposition before changing this gate.

## Member-level check: `dlr_emap_srm_characterization_2020`

Checked document: Dominik Saile et al., “Characterization of SRM plumes with
alumina particulate in subscale testing,” *CEAS Space Journal*, DOI
[10.1007/s12567-020-00338-0](https://doi.org/10.1007/s12567-020-00338-0),
published online 2020-12-23. The corpus metadata records the source PDF
SHA-256 as
`985c568fea624d3436f6cca6374b7e6c7645a0b8070edaacd1783b7d7981d2cb`; the PDF
is not bundled. The article's open-access statement applies CC BY 4.0 and says
third-party material is excluded only when identified in a credit line. The
transcribed source members below are article tables or prose. Their
captions/source pages have no separate third-party credit notice; no
raster/vector figure from this 2020 article is included in these members.

| Corpus member | Source location | Use and disposition |
| --- | --- | --- |
| `rp_emap_001_nozzle_states.csv` | Table 1, PDF page 5 | 17 direct table records; CC BY 4.0 attribution applies. Keep the RPA-predicted states distinct from measured hot-fire geometry. |
| `rp_emap_001_hot_fire_matrix.csv` | Table 2, PDF page 7 | 22 direct table records plus a separately labeled arithmetic delta; CC BY 4.0 attribution applies. |
| `rp_emap_001_binder_composition.csv` | Table 3, PDF page 7 | Direct table transcription; CC BY 4.0 attribution applies. |
| `rp_emap_001_propellant_composition.csv` | Table 4, PDF page 8 | 18 direct table records; CC BY 4.0 attribution applies. |
| `rp_emap_001_propellant_properties.csv` | Table 5, PDF page 8 | Four direct table records; CC BY 4.0 attribution applies. Ambiguous units remain explicitly unresolved. |
| `rp_emap_001_measurement_capabilities.csv` | Table 6, PDF page 9 | 17 direct table records; CC BY 4.0 attribution applies. Parenthesized/uncertain capability marks remain qualified. |
| `rp_emap_001_feedstock_particle_sizes.csv` | Methods prose, PDF pages 7–8 | Four direct prose records; CC BY 4.0 attribution applies. |

Required attribution for these adapted data members: “Adapted from D. Saile et
al., ‘Characterization of SRM plumes with alumina particulate in subscale
testing,’ *CEAS Space Journal* (2020),
[https://doi.org/10.1007/s12567-020-00338-0](https://doi.org/10.1007/s12567-020-00338-0),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Values transcribed and reformatted; source label and table inconsistencies
are retained with corpus caveats.” Keep this attribution with any redistributed
copy of those members.

## Member-level check: `dlr_emap_overview_2019`

The official [DLR eLib record](https://elib.dlr.de/129440/) identifies the
2019 FAR conference paper and reports Open Access: Yes, Gold Open Access: No;
that access status does not state reuse terms. The coauthor institution's
[Politecnico di Milano repository record](https://re.public.polimi.it/handle/11311/1111968)
marks its copy “Accesso riservato” and states that repository documents are
copyrighted with all rights reserved unless otherwise indicated. Text search
of the [DLR-hosted PDF](https://elib.dlr.de/129440/1/FAR2019_Saile_OverviewToESAEMAP_maxRes.pdf)
for copyright, license, and permission terms found no matches. Treat
redistribution of source-figure crops and derived traces as pending until the
applicable terms are established.

The corpus records source PDF SHA-256
`6809036df26cbde0785cfbe12f1fb546d1c9524b8cc88d003b900c5c456a6f89`. The
source PDF is not bundled, so this audit has not recomputed that digest. There
is a provenance URL mismatch: `data/source_manifest.csv` includes
`...OverviewToESA-EMAP_maxRes.pdf`, while the v6/v7 dataset builders and
embedded metadata use
`...OverviewToESAEMAP_maxRes.pdf`. The latter URL resolves to the 18-page PDF
linked above. Reconcile the manifest URL and verify the PDF against the
recorded digest in the next source-corpus revision before relying on a rebuild.

| Corpus member | Source location | Rights status |
| --- | --- | --- |
| `data/rp_pvel_001_l2f_velocity_counts.csv` | Figure 15, PDF page 12; 161 vector-path markers | Pending document-level reuse terms. |
| `data/rp_pvel_001_visible_window_summary.csv` | Derived from Figure 15 markers; 3 rows | Pending with source data. |
| `data/rp_emap_rad_001_uvvis_relative_spectrum.csv` | Figure 16, PDF page 13; 758 raster-envelope columns | Pending document-level reuse terms. |
| `data/rp_emap_rad_001_ftir_relative_envelopes.csv` | Figure 17, PDF page 13; 708 raster-envelope columns | Pending document-level reuse terms. |
| `data/rp_emap_rad_001_gardon_time_history.csv` | Figure 22, PDF page 15; 922 pressure/heat-flux samples | Pending document-level reuse terms. |
| `source_excerpts/rp_pvel_001_figure15.png` | Crop of Figure 15 | Hold from redistribution pending permission/terms. |
| `source_excerpts/rp_emap_rad_001_figure16.png` | Crop of Figure 16 | Hold from redistribution pending permission/terms. |
| `source_excerpts/rp_emap_rad_001_figure17.png` | Crop of Figure 17 | Hold from redistribution pending permission/terms. |
| `source_excerpts/rp_emap_rad_001_figure22.png` | Crop of Figure 22 | Hold from redistribution pending permission/terms. |

The two benchmark metadata JSON files retain the same source digest and
excerpt hashes. Five corpus plots render the derivative velocity, spectral,
and Figure 22 products; these remain coupled to the pending data disposition.
The source record and corpus-local provenance identify the terms needed for
review, but do not establish that permission.

## Member-level check: `dlr_hotflow_piv_2026`

Checked document: Dominik Saile, Viktor Kühl, and Ali Gülhan, “Aerodynamic
excitations in the near wake of space launchers: insights from hot-flow
experiments using high-speed PIV,” *Experiments in Fluids* 67:33 (2026), DOI
[10.1007/s00348-026-04184-4](https://doi.org/10.1007/s00348-026-04184-4).
The [DLR-hosted article PDF](https://elib.dlr.de/222882/2/Saile_et_al-2026-Experiments_in_Fluids.pdf)
states CC BY 4.0 and explicitly includes images and third-party material
unless a credit line says otherwise. The paper says no datasets were
generated or analyzed; the corpus therefore retains these as published-figure
digitizations and direct prose/table transcriptions, not raw campaign exports.
The relevant Table 1 and Figure 19 captions/source-page text have no separate
third-party credit notice. This source-member disposition is limited to the
listed content and does not establish raw-data availability.

The corpus metadata records source PDF SHA-256
`c70a38a9a2032dd1d4f1b7c8144f3f645988938aa209c8690a7588f07a484f72`; the PDF
is not bundled. The versioned figure crop is tracked in the corpus metadata
with SHA-256
`4a51a4d328ac320c82049a6ea4bf29918be86f8eac3a0c35b3bae2a8281b0860`.

| Corpus member | Source location | Use and disposition |
| --- | --- | --- |
| `data/rp_hotwake_001_frequency_features.csv` | Article prose, PDF pages 6, 10, 15, and 16; 16 records | Direct prose transcription under CC BY 4.0. |
| `data/rp_hotwake_001_piv_sampling_locations.csv` | Table 1, PDF page 14; 8 records | Direct table transcription under CC BY 4.0. |
| `data/rp_hotwake_001_pressure_traces.csv` | Figure 19-1, PDF page 21; 593 points | Digitized published trace under CC BY 4.0; source notes sensor drift correction and no raw dataset. |
| `data/rp_hotwake_001_mach_disk_pressure_relation.csv` | Figure 19-2, PDF page 21; 606 points | Digitized published point cloud under CC BY 4.0; preserve hysteresis without claiming time ordering. |
| `source_excerpts/rp_hotwake_001_figure19.png` | Figure 19 crop | Source figure excerpt covered by article CC BY 4.0 based on its license statement and the checked caption. |

Required attribution for these adapted members: “Adapted from D. Saile, V.
Kühl, and A. Gülhan, ‘Aerodynamic excitations in the near wake of space
launchers: insights from hot-flow experiments using high-speed PIV,’
*Experiments in Fluids* 67:33 (2026),
[https://doi.org/10.1007/s00348-026-04184-4](https://doi.org/10.1007/s00348-026-04184-4),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Table values transcribed and Figure 19 traces digitized; changes and
digitization uncertainty are recorded in the corpus.” Retain this credit with
copies of the listed members. This does not turn the figure-derived data into
raw observations or clear any other source member.

## Member-level check: `black_brant_1997_ir`

Checked publisher record: V. Rialland, A. Guy, D. Gueyffier, P. Perez, A.
Roblin, and T. Smithson, “Infrared signature modelling of a rocket jet plume
— comparison with flight measurements,” *Journal of Physics: Conference
Series* 676 (2016), 012020, DOI
[10.1088/1742-6596/676/1/012020](https://doi.org/10.1088/1742-6596/676/1/012020).
The IOP publisher record states CC BY 3.0 and specifies author, title,
journal-citation, and DOI attribution for further distribution.

Version 8's `corpus_inventory.csv` lists only
`data/black_brant_7p9km_case.json` for `RP-IR-001` (one transcribed case
definition). The archive contains no crop, figure image, digitized spectrum,
or original DRDC 51-frame spectral cube for this source. The source manifest
states that Figures 8–10 still require digitization, and the case JSON itself
preserves that gap. The case-definition member is recorded as reusable under
the article's CC BY 3.0 terms with attribution; future figure-derived data and
any original flight frames require their own provenance and rights checks.

The article text identifies a usable figure-derived Signature comparison
target: Figure 8 plots apparent spectral intensity at 7.9 km as seen by the
sensor, with DRDC measurement resolution 4 cm⁻¹ and model resolution 5 cm⁻¹.
Figures 9 and 10 separately compare station-integrated measured radiation over
1900–5000 cm⁻¹ and over 1900–2100 / 4400–4600 cm⁻¹ bands. These are published
comparison curves, not the underlying samples or the original 51-frame cube.
The article carries CC BY 3.0 attribution terms; before distributing any
digitization, retain the complete citation and inspect the figure captions for
separate third-party credit. Figure 8 is an apparent, path-affected Signature
comparison target; Figures 9–10 are station/band-integrated comparisons. None
is a pixel-level FPA observation or detector calibration record.

Required attribution for the case member: “Adapted from V. Rialland, A. Guy,
D. Gueyffier, P. Perez, A. Roblin, and T. Smithson, ‘Infrared signature
modelling of a rocket jet plume — comparison with flight measurements,’
*Journal of Physics: Conference Series* 676 (2016), 012020,
[https://doi.org/10.1088/1742-6596/676/1/012020](https://doi.org/10.1088/1742-6596/676/1/012020),
licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
Flight and motor case parameters transcribed; original spectral-image frames
are not included.” Keep this credit with redistributed copies of the JSON
member.

## Member-level check: `x34_fastrac_plume_2000`

Checked document: C. C. Dobson, R. H. Eskridge, and M. H. Lee, “Laser
Transmission Measurements of Soot Extinction Coefficients in the Exhaust
Plume of the X-34 60K-lb Thrust Fastrac Rocket Engine,” NASA/TP-2000-210075
(2000). The [NASA NTRS record](https://ntrs.nasa.gov/citations/20000044344)
marks the report “Work of the US Gov. Public Use Permitted”; the [official
report PDF](https://ntrs.nasa.gov/api/citations/20000044344/downloads/20000044344.pdf)
contains the matching title and abstract. This member does not reproduce a
figure, photograph, or third-party image.

The only corpus data member is
`data/rp_fastrac_001_optical_summary.csv`: one row, inventoried SHA-256
`cef6faee2c5e859c6ae7c9840063707cca6f8e43af5856ba041959791803af6b`.
The extracted archive bytes match that digest. The row is explicitly a direct
abstract transcription plus unit conversion: the reported measurement plane,
extinction range, Rayleigh-assumption soot-density estimate, and 515 nm
equivalent-blackbody-temperature estimate. It may be redistributed with the
NASA report citation and its evidence caveats. It is not raw channel data, a
radial extinction profile, local gas temperature, or absolute spectral
radiance. This disposition does not cover the report's figures or the
uncollected radial-zone/time-history measurements.

The report body gives a more detailed soot-density estimate with an adjacent
uncertainty, while the abstract rounds it to approximately 0.7 microgram/cm³.
Keep the corpus's abstract-level value and evidence label intact; bind any
future comparison to the body-level uncertainty only after that value and its
measurement basis are transcribed and independently checked.

A separate [test-21 measurement intake](nasa_fastrac_2000_measurement_intake_v1.json)
records two prose-derived apparent spectral-radiance estimates and the
test-21 detector-channel-to-radiometer lag summaries from the report body.
These are text/table transcriptions under the same NTRS Public Use Permitted
notice; no figure or plot trace is reproduced. Preserve the report citation
and the stated instrument/FOV limits. This check covers only those recorded
values and does not extend to the report figures, raw synchronized emission
histories, or detector calibration files.

## Screened member: `nasa_rocketdyne_zone_radiometry_1965`

Checked document: W. F. Herget et al., “An Instrumentation System to Study
Rocket Exhaust Plume Radiative Processes,” NASA-CR-68540, Rocketdyne report
R-6288 (1965). The [NASA NTRS record](https://ntrs.nasa.gov/citations/19660003875)
states “Work of the US Gov. Public Use Permitted”; the [official report
PDF](https://ntrs.nasa.gov/api/citations/19660003875/downloads/19660003875.pdf)
is available from NTRS. No PDF, crop, or digitized curve has been added to the
repository in this screen.

Figures 22–24 (printed pages 49–51) report radial distributions of spectral
radiance, emissivity, and temperature at 4.29 μm for mixture ratios 2.4 and
1.0, and at 1.36 μm for mixture ratio 1.0. The report describes these as
reductions of line-of-sight radiance/transmittance measurements under local
thermodynamic-equilibrium and radial-symmetry assumptions. Its `N_r` quantity
is spectral radiance per unit radial distance, so it must not be compared
directly with source radiant intensity, ordinary per-ray radiance, or an FPA
pixel value. The figures are plot-derived summaries; no raw sampled arrays or
pointwise uncertainty are supplied here. Check figure credits and preserve
the report attribution and all reduction assumptions with any later
digitization.

## Member-level check: `nasa_army_rotor_ige_2015`

Checked primary source: P. E. Tanner, A. D. Overmeyer, L. N. Jenkins,
C.-S. Yao, and S. M. Bartram, “Experimental Investigation of Rotorcraft
Outwash in Ground Effect,” NASA/TM-2016-219008 (2015), [NASA NTRS record
20160006428](https://ntrs.nasa.gov/citations/20160006428) and [official PDF](https://ntrs.nasa.gov/api/citations/20160006428/downloads/20160006428.pdf).
NTRS reports “Public Use Permitted.” The report PDF states that it is a work
of the U.S. Government not subject to copyright protection in the U.S. and
shows AMRDEC Public Release Control Number PR1615. Its Figure 10 is on printed
page 19 and is captioned as mean non-dimensionalized outwash velocity
profiles at `C_T = 0.008` and `ψ = 180°` for the plotted rotor-height ratios.
This establishes a primary-source path for a fresh Figure 10 digitization;
the disposition does not extend to unrelated material or other archive
members. The extracted primary figure raster is 1430×1221 pixels and has
SHA-256
`34ce1019683c4771a1b7d1f057789f93be348c327038f4529ccdcc8073ab3889`;
the checked source PDF has SHA-256
`00b2e9dcb1fcf09f8961205a0b708085fb6d423077ce7fcabd81eba881f09d21`.

The unchanged Version 8 archive member is
`data/rw_ige_001_velocity_profiles.csv`, 355 rows, SHA-256
`9bd2cf3902db9559c2f4247bc6e4098d0215643b302c9e57cde42f62af6eb734`.
Its metadata says the values were digitized from Figure 7 of “Why UAM Needs
Real-World Rotor Wake Data,” a secondary reproduction of the NASA figure.
The quality flags count 326 ordinary markers, 20 overlap markers, 7
edge-clipped markers, and 2 author-reconstructed occluded markers. The
archive labels these as figure-digitized values, not raw observations; its
uncertainty covers digitization only and remains separate from the primary
experiment's instrument accuracy. This exact Version 8 member remains
pending; its bytes and archive digest were not modified.

The secondary source is associated in the archive metadata with ResearchGate
publication 394082816 and DOI
[10.5281/zenodo.16557012](https://zenodo.org/records/16557012). The specific
Zenodo rights field has not been verified. Zenodo states that the license is
record-specific and that its default CC BY 4.0 may be changed; do not infer
this record's license from the site default ([Zenodo rights guidance](https://support.zenodo.org/help/en-gb/2-content/21-can-i-get-permission-to-use-a-specific-record),
[license field documentation](https://help.zenodo.org/docs/deposit/describe-records/licenses/)).
The corpus digitization metadata lists secondary authors as J. Jacob,
A. Singhal, M. Fantauzzi, and P. Tanner, while the indexed ResearchGate
publication record for the same title/DOI lists Don Jacob, Talal AlHammadi,
Gianluca Valente, and Marco Fantauzzi. Reconcile those names and the exact
PDF/version against the original record before relying on any secondary
license or attribution.

**Primary-source supplement prepared:**
[`supplements/rw_ige_001_primary_v1/`](supplements/rw_ige_001_primary_v1/)
contains the regenerated CSV, peak-sample table, source metadata, exact source
figure raster, reproducible digitization script, and attribution README. Its
CSV SHA-256 is
`490c3e4879491900ddfc246b40fee6835f28a28e3b73fc65a659d6c8f6b0c6ca`; the
digitization metadata SHA-256 is
`7be72fd4b968a407e0d1c5fda89c5b5cf2a8f5b9f1ffa02ecc2658ef2a4bc551`; the
isolated supplement ZIP SHA-256 is
`917d56c540da7476d2a2b807609cd1ccc7ae65c0c70ef6d05dcc4258c13c5a84`.
The supplement contains 355 unique rows: 331 ordinary detections, 16
overlap detections, 7 edge-clipped markers, and 1 explicitly reconstructed
occluded black marker. Its 353 detected points, censored boundary point, and
reconstruction are all derived from the NASA primary Figure 10. The source
bundle's ZIP integrity check passes. A visual overlay places the digitized
coordinates on the primary markers. The script checks both source hashes
before generation. Its stored ZIP entries have normalized timestamps and
permissions; two independent replays produced byte-identical archives with
the recorded ZIP digest. Ruff and Python compilation pass for the generator.

The peak table is a maximum over the plotted probe-height samples, not a
continuous extremum. The report prose summarizes peak locations at
`r/R=1.7–1.8` regardless of rotor height, while the primary-figure sampled
maximum for `z/R=2.09` is at `r/R=1.5`. Preserve this apparent figure/prose
discrepancy as a limitation rather than presenting the sampled peak as a
resolved physical maximum.

**Disposition:** the isolated primary-source supplement is checked for use
with the NASA report citation and evidence caveats. Keep the unchanged Version
8 member pending and do not redistribute the combined Version 8/alignment
archives while other source/member rights remain unresolved. Ground-pressure
data and provider-bound acceptance are outside this member check and remain
open. The secondary Zenodo record's exact license and author metadata remain
unverified, but are not required for the primary-source replacement.

## Member-level check: `dlr_emap_srm_particles_final_2020`

Checked source: F. Maggi et al., “Experiments for Collection and
Characterization of Particles Exiting from Solid Propellant Rocket Nozzles,”
AIAA Propulsion and Energy 2020 Forum, DOI
[10.2514/6.2020-3932](https://doi.org/10.2514/6.2020-3932). The official
[DLR eLib record](https://elib.dlr.de/136747/) identifies the AIAA paper and
reports Open Access: Yes, Gold Open Access: No. Its [DLR-hosted PDF](https://elib.dlr.de/136747/1/Maggi_2020_Experiments%20for%20collection%20and%20characterization%20of%20particles.PDF)
was checked for a copyright or license statement; text extraction finds no
such notice. The official [AIAA rights and permissions policy](https://aiaa.org/publications/publish-with-aiaa/rights-and-permissions/)
says AIAA content is subject to the copyright terms executed for the work and
directs users to seek permission from the copyright holder to reprint
material. Neither the repository's access flag nor the absence of a
text-extractable notice supplies a redistribution license. Keep the use
pending until the paper's actual copyright selection or a permission covering
these adaptations is verified.

The DLR eLib record 136755, “Experimental Modeling of Alumina Particulate in
Solid Booster: Final Report,” is a separate 872-page unpublished project
report. It is not the source PDF named in the Version 8 manifest for this
source ID and is not used to clear the members below.

| Corpus member | Source use | SHA-256 | Rights disposition |
| --- | --- | --- | --- |
| `data/rp_part_002_final_metrics.csv` | One direct prose transcription of final Run 24 scalar metrics | `612ab83f81a5cfa44596506e0131a3534f8f573f9e8037d79748de76223e0376` | Pending permission for adapted/transcribed material. |
| `data/rp_part_002_final_curve_trace.csv` | 55 vector-curve vertices from the published final particle distribution; adaptive plot vertices, not histogram bins | `7ea50fe769ad627b071f8888061d9de2307b4f2d367e2bf3f6ff275fb8c6533f` | Pending permission for figure-derived data. |
| `data/rp_part_002_treatment_comparison.csv` | Three-row derived comparison of preliminary and completed sample treatment | `6cec8e70fc32523822852efac8eef2af8a06b56072df383dbc16c0f716164303` | Pending with the underlying source values. |

The source PDF is not bundled in Version 8. The corpus preserves the source
claim that incomplete treatment caused shoulders in preliminary results and
that the completed Run 24 distribution is monomodal; it does not turn the 55
plotted vertices into raw measurement bins or supply measurement uncertainty.
Keep the metadata caveats and evidence type if reuse permission is obtained.
This disposition does not cover the separate 2019 EMAP paper, the
characterization article, the 872-page report, or any other EMAP member.
