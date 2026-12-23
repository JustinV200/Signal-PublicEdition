"""`python -I -m vault.cli`: lets agents' child processes run `vault dialog ...`."""

from vault.cli.main import main

raise SystemExit(main())
