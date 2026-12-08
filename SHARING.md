# Sharing review

## Included

Application source, UI, automated tests, synthetic samples, pinned Python dependencies, portable proxy code, generic installation helpers, research/source notes and a curated development-process guide.

## Excluded

Private environment files and credentials; uploaded artwork and generated output; project/session/download databases; logs and backups; virtual environments, caches and build artifacts; hosting-account manifests and deployment IDs; personal deployment logs; private home-network integration scripts; desktop/tool configuration; exported design canvases; conversation transcripts; and the original Git directory.

## Sanitization

- Replaced a personal name in the render-cost message with a neutral estimate label.
- Removed personal domains, account-specific hostnames, personal home paths and unrelated home-server service names.
- Made the default studio return address localhost and used reserved example domains in tests. Production URLs must be explicitly configured.
- Removed installation-specific network bootstrap helpers and the native installer's dependency on those helpers. The generic timer uses UTC.
- Removed the forwarding artifact's dependency on a hosting-account project manifest. The included ESM worker can be packaged without a deployment account.
- Reconciled stale agent instructions with the current deferred-cutting and artwork-only scope.
- Expanded Git/Docker exclusions and added an empty environment template.

The source images are synthetic. Their bundled JPEGs were inspected visually and checked for EXIF/GPS metadata. Their source color profile is preserved.

## Checks and limits

The local audit compares the entire shared file set with known private credential values without printing them. The included generic scanner checks for credential formats, private key material, personal home paths, non-example email addresses, deployment IDs, runtime files and personal JPEG metadata. It reports file locations without printing matched secrets. These checks support review; they cannot guarantee detection of every possible unknown secret or identity clue.

The prepared repository starts with a new neutral author identity and no earlier history. Future commits may inherit your own Git name/email unless you configure them. Uploading under an existing GitHub account associates the repository with that account, whose public profile and other public repositories may be discoverable. It does not change access to other private repositories. A ZIP can be reviewed without a GitHub account link.

The main application and live installation are unchanged. This copy's deployment defaults are intentionally generic and must be configured and verified for any new installation. See VALIDATION.md for what was actually run. No reuse license or public hosting destination has been selected.
