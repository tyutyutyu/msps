# MSPS - Maven Settings Profile Switcher

![PyPI - Version](https://img.shields.io/pypi/v/msps?style=for-the-badge)
![PyPI - Python Version](https://img.shields.io/badge/dynamic/json?query=info.requires_python&label=python&url=https%3A%2F%2Fpypi.org%2Fpypi%2Fmsps%2Fjson&style=for-the-badge)
![PyPI - License](https://img.shields.io/pypi/l/msps?style=for-the-badge)

MSPS is a user-friendly tool that simplifies switching between various Maven
settings profiles.

## The problem

Profiles let you set up repositories or servers for each project or
environment, streamlining your workflow and keeping your workspace clean. You
can set up different settings for personal coding, testing new tools, and
work. However, there are a few settings, like mirror configurations, that
can't be tucked away in profiles.

This means if you need to switch between a private mirror in one environment
and the Maven Central in another, you'll need to make those adjustments
directly in the settings.xml file itself, or you might need to replace the
entire file. This can be cumbersome, especially when managing many profiles and
switching between them frequently.

## :hammer: Requirements

- Python 3.14 or later

> [!NOTE]
> Only Linux is covered by automated tests. On systems without symbolic link support, use [copy mode](#copy-mode).

## :floppy_disk: Installation

```bash
pip install msps
```

## :gear: Configuration

### Maven settings profiles

The tool expects the Maven settings profiles to be stored in the Maven home directory.

MSPS first checks the `M2_HOME` environment variable to identify the Maven home directory. If this variable is not set, it searches for the `.m2` directory within the user's home directory.

The profiles should be named in the following format:

```plain
settings__profile_name.xml
```

### First use

If you already have a `settings.xml` in the Maven home directory, MSPS does not touch it, unless it is a symbolic link or a regular file with exactly the same content as one of the profile files. To adopt it, rename it to `settings__<name>.xml` and run `msps switch <name>`:

```plain
mv ~/.m2/settings.xml ~/.m2/settings__default.xml
msps switch default
```

## :wrench: Usage

```plain
msps <command> [profile]
```

### Commands

- `switch` - Switch to the next available profile or the specified profile (`--copy` copies the file instead of linking it).
- `list` - List available profiles.
- `current` - Print the active profile in a machine-readable form (`--json` for JSON).
- `show` - Print the content of a profile's settings file (the active profile when none is given).
- `diff` - Print the unified diff of two profiles' settings files.

### Profile

- The name of the profile to switch to, to show, or (two names) to compare with `diff`.

## :package: Copy mode

By default, MSPS activates a profile by making `settings.xml` a symbolic link to the profile file. That does not work everywhere: on Windows, creating symbolic links needs administrator rights or Developer Mode, and some Docker bind mounts and tools cannot follow a link that points outside the mounted directory. In such environments, use copy mode: MSPS writes `settings.xml` as a regular file with the same bytes as the profile file. The write is atomic, so a failed switch keeps the previous `settings.xml`.

```bash
msps switch --copy work
```

Set the environment variable `MSPS_COPY=1` to enable copy mode without the option:

```bash
export MSPS_COPY=1
msps switch work
```

With a copy there is no link target, so the active profile is the profile whose file has exactly the same content as `settings.xml` (the first by name when several match). `msps current` and the rotation of `msps switch` use the same rule.

MSPS never overwrites a `settings.xml` that you edited by hand, in either mode. A regular `settings.xml` is replaced only when it is a copy that is byte-identical to a profile file. Otherwise `msps switch` exits with code 1 and leaves the file unchanged. To keep your edits, save the file as a profile and switch to it:

```plain
mv ~/.m2/settings.xml ~/.m2/settings__edited.xml
msps switch --copy edited
```

## :keyboard: Shell completion

MSPS can complete commands and options with the Tab key in bash, zsh, fish and PowerShell.

Install the completion for your current shell, then restart the shell:

```bash
msps --install-completion
```

To print the completion script instead of installing it, for example to review it or to place it yourself:

```bash
msps --show-completion
```

For `msps switch`, `msps show` and `msps diff`, the Tab key also completes the profile names found in the Maven home directory:

```plain
$ msps switch w<Tab>
$ msps switch work
```

## :man_mechanic: Examples

### Unspecified profile switch

The tool will automatically switch to the next available profile.

```bash
msps switch
```

```plain
╭──────────── Maven Settings Profile Switcher ────────────╮
│                                                         │
│  Profile changed from current_profile to next_profile.  │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

### Switch to profile

The specified profile will be activated.

```bash
msps switch work
```

```plain
╭───────────── Maven Settings Profile Switcher ──────────────╮
│                                                            │
│  M2_HOME: /home/testuser/.m2/                              │
│  Available settings profiles:                              │
│    - personal (/home/testuser/.m2/settings__personal.xml)  │
│    - work (/home/testuser/.m2/settings__work.xml)          │
│  Profile changed from personal to work.            │
│                                                            │
╰────────────────────────────────────────────────────────────╯
```

### Switch to non-existent profile

No changes will be made if the specified profile is not found.

```bash
msps switch target_profile
```

```plain
╭───────────── Maven Settings Profile Switcher ──────────────╮
│                                                            │
│  Missing profile: target_profile                           │
│                                                            │
│  M2_HOME: /home/testuser/.m2/                              │
│  Available settings profiles:                              │
│    - personal (/home/testuser/.m2/settings__personal.xml)  │
│    - work (/home/testuser/.m2/settings__work.xml)          │
│  No changes were made.                                     │
│                                                            │
╰────────────────────────────────────────────────────────────╯
```

### List available profiles

```bash
msps list
```

```plain
╭───────────── Maven Settings Profile Switcher ──────────────╮
│                                                            │
│  Available settings profiles:                              │
│    - personal (/home/testuser/.m2/settings__personal.xml)  │
│    - work (/home/testuser/.m2/settings__work.xml)          │
│                                                            │
╰────────────────────────────────────────────────────────────╯
```

### Show the active profile

`msps current` prints only the name of the active profile, so scripts can read it.

```bash
msps current
```

```plain
work
```

With `--json` it prints one JSON object with the profile name and the absolute path of the profile file.

```bash
msps current --json
```

```plain
{"profile": "work", "path": "/home/testuser/.m2/settings__work.xml"}
```

When there is no active profile (`settings.xml` is missing, is a regular file that matches no profile file, points to a file that is not a discovered profile, or no profile file exists), nothing is written to stdout in plain mode, `--json` prints `{"profile": null, "path": null}`, a one-line reason is written to stderr, and the exit code is 1.

### Show the active profile in the shell prompt

```bash
PS1='[$(msps current 2>/dev/null)] \$ '
```

### Show a profile's settings file

`msps show` prints the content of a profile's settings file, so you do not have to open it in the Maven home by hand. Without an argument it shows the active profile.

```bash
msps show work
```

In a terminal the XML is syntax-highlighted. When the output is redirected or piped, the file's bytes are written unchanged, so this produces an identical copy:

```bash
msps show work > copy.xml
```

An unknown profile name prints the `Missing profile` panel and exits with code 1. Without an argument and without an active profile, a one-line message is written to stderr and the exit code is 1.

> [!WARNING]
> The file is shown exactly as it is, unmasked, like `cat` would. Settings files often contain repository passwords, so be careful when sharing the output.

### Compare two profiles

`msps diff` prints a unified diff (three lines of context) of two profile files, so you can see which lines differ without running an external diff tool.

```bash
msps diff work home
```

The header names are the file names `settings__work.xml` and `settings__home.xml`. In a terminal the diff is highlighted. When the output is redirected or piped, the plain unified diff text is written, so it can be saved or passed to other tools for review:

```bash
msps diff work home > profiles.diff
```

Unlike the POSIX `diff` tool, `msps diff` exits with code 0 whenever the comparison ran, whether or not the files differ, because exit code 1 means an error in msps. When the profiles are identical, including when the same profile is given twice, nothing is written to stdout and the line `Profiles work and home are identical.` is written to stderr. An unknown profile name prints the `Missing profile` panel for the first unknown name and exits with code 1.

> [!WARNING]
> The diff shows the lines exactly as they are in the files, unmasked. Settings files often contain repository passwords, so be careful when sharing the output.

## :lock: Security

To report a vulnerability privately, follow the security policy in [SECURITY.md](SECURITY.md). Do not open a public issue for it.
