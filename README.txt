MY FX Compare V0.4.1 - SCOPED ENV FIX

Why: the previous installer refused to overwrite a locally modified .gitignore. This installer does NOT change or compare .gitignore. It validates that .env and .secrets/ ignore rules exist, and strictly checks only four existing core Python/dependency files against the reviewed GitHub version.

1. Put apply_v041_scoped.py in C:\xampp\htdocs\project\my-fx-compare\
2. PowerShell:
   cd C:\xampp\htdocs\project\my-fx-compare
   python apply_v041_scoped.py
   python -m pip install -r requirements.txt
   python -m unittest discover -s tests -v
   python sandbox_fx_validation.py --live

Changes if preflight passes:
   sandbox_fx_validation.py
   sandbox_fx_test.py
   visa_mastercard_sandbox/mastercard.py
   requirements.txt
   + visa_mastercard_sandbox/credentials.py
   + tests/test_v041_credentials.py

Local .gitignore and standalone scripts are NOT modified. Backups kept under .git/my-fx-v041-backup so they cannot be accidentally added to Git. This installer never reads your .env or credentials. Never commit .env or .secrets.

If another file has changed, abort is expected: do not reset or force overwrite; obtain a merged patch instead.
