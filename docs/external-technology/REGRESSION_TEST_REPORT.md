# Regression report
- Full CI passed after initial source identity patch: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46253356661.
- Full CI passed after HSSS development component: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46253472024.
- Targeted/live HSSS control passed (4 tests): https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46253472071.
- Full CI passed after legacy payload checkpoint quarantine and request history: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46253723277.
- Competitor control: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46253947409; combined CI: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46253947360; both completed successfully.
- Controls are synthetic for storage/recovery and real public data for retrieval. No synthetic approvals used for clinical decisions.

- Production-path review alias comparison and full CI succeeded: https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46254500696 and https://github.com/ahmedkam997/scimed-srma-scout-cloud/actions/runs/46254500646. No incremental reference matches; flag disabled by default. Final regression for default-off behavior is required before merge.
