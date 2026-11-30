# Test data sources

- `g05_nav.rnx`, `g05_nav.txt`, `mini.sp3`: from the original repository (BKG broadcast file and ESA final orbits,
  14 May 2024).
- `brdc1180_8sats.21n` and `cod_2021118_18h_8sats.sp3`: real data for 28 April 2021, trimmed to eight GPS
  satellites. The broadcast file (IGS merged, RINEX 2, 17:59 to 23:59 GPST) and the CODE final MGEX orbit and clock
  file (18:00 to 24:00, 5 minutes) come from the unit-test data of gnss_lib_py
  (https://github.com/Stanford-NavLab/gnss_lib_py, MIT licence), which took them from the IGS archives. They are
  used to check message selection and the error growth outside the curve-fit interval on real orbits.
