# Frozen comparison for independent offline qualification

All source cohorts below were previously inspected. Results are exploratory.
Freeze this protocol before scoring the new candidates. Use mg/dL and horizons
30, 60, 90 and 120 minutes. Leave the application and its five-minute synthetic
contract untouched.

* Point hypothesis. A fixed 50:50 blend of the archived point model and
  persistence might reduce errors when predicted changes transfer poorly.
  Compare it at all four horizons on exactly the same windows with the original
  and persistence. Use the frozen five-minute history/analogue predictor and the
  native fifteen-minute Manchester ridge. No hyperparameter search or refit.
* Interval hypothesis. For five-minute data, large recent observed variability
  may require wider intervals. Calibrate a separate absolute residual radius
  at each horizon using Manchester only, assigning equal participant mass.
  Split observed 60-minute standard deviation at the participant-balanced
  Manchester median. Each stratum uses the 90th percentile of errors.
  Compare against a single participant-balanced Manchester 90th percentile
  and the original development radius. Preserve the original point forecast.
  Bristol and D1NAMO have no role in fitting. Keep true outcomes and measured
  inputs separate. Report widths, interval scores, nonpositive lower bounds and
  participant-level coverage. One study's quantiles carry no coverage guarantee.
* Primary descriptors. Participant-balanced MAE, RMSE, median absolute error
  and signed bias. Report paired participant-bootstrap mean MAE delta intervals
  (2,000 replicates, seed 42617). Include all eligible pre-abstention windows
  and disclose would-withhold counts separately. No windows interpolated.
* Decision. Retain frozen models unless the candidate beats both comparators
  at every horizon in every evaluated cohort. Any promotion would still need
  independent prospective evaluation. For intervals require 90% coverage and
  no more than 125% of the original mean width at each horizon, per cohort.
* Native experiments. Use checksum-verified files for all eligible Shanghai and
  Dutch Abbott participants. Manchester fit the native ridge. It is excluded
  from native evaluation. Bristol mixed-cadence sections are independently
  replayed with the archived reader. Effective retrospective lead and logger
  latency cannot be observed in these source files.

