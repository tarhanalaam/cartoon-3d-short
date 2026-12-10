# Security Policy

## Supported Versions

This project has no numbered releases. Only the latest commit on `main` gets security fixes.

| Version              | Supported          |
| -------------------- | ------------------ |
| `main` (latest)      | :white_check_mark: |
| Older commits, forks | :x:                |

## Reporting a Vulnerability

Please **don't open a public issue** for a security problem. Report it privately through GitHub: go to the repo's **Security** tab, then **Report a vulnerability**.

Include:
- the file and line, or the script or command involved;
- steps to reproduce, and what an attacker could do with it;
- your OS, and your Node, Python and Blender versions, if they matter.

What to expect:
- **Acknowledgement** within 7 days.
- **Updates** at least every 14 days until the report is closed.
- **Accepted:** a fix lands on `main`, and you're credited in the advisory unless you'd rather not be.
- **Declined:** you get a short explanation, such as that it's out of scope or not exploitable.

**Scope.** The pipeline runs locally on your own machine. In scope:
- the scripts in `scripts/`, `templates/` and `models/`;
- the local export server (`templates/export/export_server.mjs`) and the browser it launches.

Out of scope:
- vulnerabilities in dependencies (Node packages, Python libraries, Blender, ffmpeg, Chrome): report those upstream;
- anything that needs an attacker to already control your machine or the project folder.
