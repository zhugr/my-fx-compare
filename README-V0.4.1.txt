MY FX COMPARE — V0.4.1 LOCAL REPOSITORY PATCH
===========================================
Reviewed GitHub repository: zhugr/my-fx-compare, main at 25add95b161df90249563be5b96d696c891036a8

The GitHub connector could read the project but returned HTTP 403 when asked to create a branch.
No GitHub files were changed by this assistant.

1. Keep your local .env and .secrets private. NEVER share them.
2. Extract apply_v041.py into C:\xampp\htdocs\project\my-fx-compare\
3. Confirm your local code matches the GitHub-reviewed version. An intentional blob-SHA
   check aborts if any of the reviewed files have changed. No files change on a preflight error.
4. Run in PowerShell:
      cd C:\xampp\htdocs\project\my-fx-compare
      python apply_v041.py
      python -m pip install -r requirements.txt
      python -m unittest discover -s tests -v
      python sandbox_fx_validation.py --live
5. If all tests pass, review: git diff --stat ; git diff --check ; git status --short
6. Commit and push ONLY after confirming that .env and .secrets are not tracked:
      git ls-files .env .secrets
   (This should print NOTHING.)

Expected local .env entries (fill values locally):
  VISA_SANDBOX_USERNAME=
  VISA_SANDBOX_PASSWORD=
  VISA_CERT_PATH=.secrets/visa/cert.pem
  VISA_KEY_PATH=.secrets/visa/privateKey-xxxx.pem
  MASTERCARD_CONSUMER_KEY=
  MASTERCARD_KEYSTORE_PASSWORD=
  MASTERCARD_KEYSTORE_PATH=.secrets/mastercard/sbx_signing.p12
  FX_API_ENVIRONMENT=sandbox
  FX_ALLOW_PRODUCTION=false

The example privateKey-xxxx.pem filename is treated as a placeholder and
resolved by discovering EXACTLY ONE privateKey-*.pem locally.

WHAT THE PATCH CHANGES
- New visa_mastercard_sandbox/credentials.py: reads .env and validates sandbox safety.
- sandbox_fx_validation.py: no more manual credential prompts; load Mastercard p12 once.
- sandbox_fx_test.py: same automatic local credentials.
- visa_mastercard_sandbox/mastercard.py: optional cached signer for repeated requests.
- Three legacy test scripts: repair os import and local .env loading.
- Mastercard Standard test script: fix uninitialized 'data' response on a failed request.
- requirements.txt: add python-dotenv.
- tests/test_v041_credentials.py: new offline regression tests.
- .github/workflows/check.yml: Python unit tests in CI (without secrets).
- .gitignore: ignore backup directory; existing secrets protections retained.
- README.md: new usage section.

AUTOMATIC BACKUPS
The patcher creates a private .v041-backup/ copy of each original tracked file.
This backup is Git-ignored; do not upload it. If you need to roll back, restore
those files manually from the backup after checking your worktree.

IMPORTANT
The installer has NOT been executed against your Windows checkout. Real Visa/Mastercard
API requests can only be validated there because the secrets are not available to the
assistant. It never enables Production access, saves rates, or uploads credentials.
