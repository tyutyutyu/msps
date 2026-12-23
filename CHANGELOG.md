# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Releases up to and including 1.0.4 are documented at https://github.com/tyutyutyu/msps/releases.

## [Unreleased]

## [1.1.0] - 2026-12-23

### Added

- A security policy (`SECURITY.md`) describes how to report a vulnerability privately through GitHub.
- `msps switch --copy` (or `MSPS_COPY=1`) activates a profile by copying its file to `settings.xml` instead of linking it, for systems without symbolic link support. A regular `settings.xml` that is byte-identical to a profile file counts as that profile (the first by name when several match) and is replaced by `msps switch` in both modes; one that matches no profile is still never overwritten.
- Shell completion is documented in the README (`msps --install-completion` and `msps --show-completion`), and `msps switch` completes profile names.
- Every GitHub Release includes a Sigstore-signed CycloneDX 1.5 SBOM (`msps-<version>.cdx.json`) that lists the locked runtime dependency versions.
- `msps current` prints the active profile name for scripts and shell prompts, and `msps current --json` prints the name and the profile file path as JSON. Both exit with code 1 and report the reason on stderr when there is no active profile.
- `msps show [profile]` prints the content of a profile's settings file (the active profile without an argument): XML-highlighted in a terminal, byte-identical when redirected or piped. The file is shown unmasked.
- `msps diff <profile_a> <profile_b>` prints the unified diff of two profiles' settings files: highlighted in a terminal, plain text when redirected or piped. It exits with code 0 whenever the comparison ran, and reports identical profiles on stderr. The lines are shown unmasked.

### Changed

- Minimum supported Python version is now 3.14 (previously 3.13).

### Fixed

- `msps switch` creates the `settings.xml` link when it does not exist yet, instead of failing with a traceback.
- `msps list` works when `settings.xml` is a regular file, and `msps switch` refuses to touch it, explains how to adopt it, and leaves it unchanged.
- Every command prints a readable message and exits with code 1 when no profile file exists in the Maven home, instead of showing a traceback.
- A `settings.xml` link that points to something other than a discovered profile is treated as having no current profile and is replaced by `msps switch`.
- `msps switch` checks that the profile file exists and is located directly in the Maven home before switching.
- The `settings.xml` link is replaced atomically, so a failed switch keeps the previous link.
- Operating system errors during a switch are reported as a message that includes the error text, with exit code 1.
