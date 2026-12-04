## Summary
- Briefly describe the change and why it is needed.

## Verification & Quality Checklist
- [ ] Commits are signed off under the **DCO** (`git commit -s` / `Signed-off-by:`).
- [ ] Regression or unit tests added (zero unmocked external network calls).
- [ ] All backend Python modules remain `<= 250` lines with business logic in `services/`.
- [ ] `make verify` and `make security-scan` pass cleanly.
- [ ] `cd frontend && npm test -- --run && npm run build` passes cleanly (if UI touched).
