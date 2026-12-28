# CertaintyEdge collaboration instructions

This is a portfolio and learning project. Implement one milestone at a time; do not jump ahead and present planned work as complete.

- Keep retail data provenance and original source files unchanged.
- Do not use private employer or customer data. Use the documented, appropriately credited public dataset.
- Never report invented metrics or claim real-world operational gains from simulation.
- Preserve event semantics: positive sales, returns/cancellations, adjustments, and missing customer IDs are different business cases.
- Prevent temporal leakage; chronological validation, calibration and test sets are disjoint.
- Build every feature with testable acceptance criteria, reproducible scripts and understandable documentation.
- Before finishing a coding change, run `python -m unittest discover -s tests -v` and document verification or blockers.
- Request a user decision before introducing paid services, publishing a repository, or changing the core research question.
- Keep unnecessary infrastructure out of the project until the requirements justify it.
