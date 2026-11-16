# Security

## In place
Password login (constant-time check, random generated password), 10 wrong passwords = 5 minute lock per address, request-forgery header on every change, content security policy and no inline scripts, path whitelist for static files, escaped output, secrets masked in the API, config file permissions 0600, service runs as a normal user with NoNewPrivileges, Tailscale access, HTTPS through `secure-access.sh`.

## To add
1. Signed updates and two-factor login on GitHub (a taken-over account would reach every Pi)
2. Separate user accounts, roles, audit log
3. Locking down the Pi: change the default password, SSH keys only, firewall, stricter service limits (ProtectSystem, PrivateTmp)
4. Encrypted secrets (tokens and keys are plain text in the config file today)
5. Camera privacy: off by default option, retention limit, privacy note
