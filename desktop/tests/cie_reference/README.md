# CIE colour reference fixtures

These three CSVs and their metadata are unmodified CIE datasets under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Keep the metadata and attribution with copies. The published SHA-256 for each CSV is pinned in [the offline tests](../test_colorimetry_reference.py).

- International Commission on Illumination (CIE), Vienna, AT, 2019. [CIE 1931 chromaticity coordinates of spectrum loci, 2 degree observer](https://doi.org/10.25039/CIE.DS.mifmy4x4). [CSV](https://files.cie.co.at/Publications-datasets/CIE_cc_1931_2deg.csv)
- International Commission on Illumination (CIE), Vienna, AT, 2019. [CIE 1964 chromaticity coordinates of spectrum loci, 10 degree observer](https://doi.org/10.25039/CIE.DS.qnm382a6). [CSV](https://files.cie.co.at/Publications-datasets/CIE_cc_1964_10deg.csv)
- International Commission on Illumination (CIE), Vienna, AT, 2017. [Spectral radiance factors of 99 test samples for the CIE colour fidelity index calculation, 1nm wavelength steps](https://doi.org/10.25039/CIE.DS.8svs5rqd). [CSV](https://files.cie.co.at/Publications-datasets/CIE_srf_cfi_1nm.csv)

The derived numeric table `colour_047.csv` is also distributed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It contains computed XYZ, xy and CIELAB values from these 99 spectral radiance factors under the three [CIE illuminants](../../assets/cie/README.md) and the two standard observers, using [Colour 0.4.7](https://colour.readthedocs.io/en/latest/generated/colour.colorimetry.msds_to_XYZ_integration.html). The computation is in `verify_colour.py`. The resulting values are project validation data, without any claim of CIE endorsement. These factors are numerical test inputs, not measured gemstone transmittances.
