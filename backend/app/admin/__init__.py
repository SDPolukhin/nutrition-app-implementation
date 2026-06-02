"""Operator CLI for instance-administration tasks.

Run via ``python -m app.admin <subcommand> ...``. Bypasses the HTTP API
entirely — minting and revoking ``is_instance_admin`` is reserved for
operators with shell access to the deployment, so a compromised admin
HTTP account cannot escalate. See components/user/component.md
(Instance Administration).
"""
