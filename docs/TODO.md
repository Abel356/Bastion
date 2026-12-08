# TODO — December 9, 2026

**Run the offline evaluation gate in GitHub Actions.** Run `python -m
app.eval_smoke` on pushes to `main` and on pull requests without Cohere
credentials. Preserve the command's exit status and upload its JSON report
on both pass and fail. Verify that a controlled mismatch fails the check and
leaves a readable report.
