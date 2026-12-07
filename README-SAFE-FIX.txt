MY FX Compare v0.4.1 SAFE / SCOPED REPAIR

Your original installer aborted because visa_sandbox_test.py differed from the reviewed version.
DO NOT delete, reset, or overwrite this file. This installer deliberately leaves
visa_sandbox_test.py, mastercard_sandbox_test.py, mastercard_enhanced_test.py,
README.md, app.js, website files, and GitHub Actions unchanged.

1) Place apply_v041_safe.py in C:\xampp\htdocs\project\my-fx-compare\
2) In PowerShell, cd C:\xampp\htdocs\project\my-fx-compare
3) python apply_v041_safe.py
4) python -m pip install -r requirements.txt
5) python -m unittest discover -s tests -v
6) python sandbox_fx_validation.py --live

Only these EXISTING files are changed if SHA checks match:
  sandbox_fx_validation.py
  sandbox_fx_test.py
  visa_mastercard_sandbox/mastercard.py
  requirements.txt
  .gitignore
The installer adds:
  visa_mastercard_sandbox/credentials.py
  tests/test_v041_credentials.py

All existing files listed above are backed up in .v041-backup/ before writing.
If any core file differs, the installer aborts without changes.
Do not upload .env, .secrets, backup files, or private keys to GitHub.

Note: standalone legacy scripts were not modified; use the main sandbox_fx_validation.py --live command to test.
