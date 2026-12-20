# Publishing Stable

Run **Build Stable** from the default branch in GitHub Actions. Choose a three-part version such as `1.0.0`, with each number between 0 and 999. Use a newer version for each publication. Enter plain-text release notes for the app. Build-only runs leave the public catalog unchanged.

| Target | Packages |
| --- | --- |
| Windows | Certum-signed x64 installer and portable x64 and ARM64 archives |
| Linux | x64 installer and portable x64 and ARM64 archives |
| macOS | Developer ID signed and notarized installers and apps for Intel and Apple silicon |
| Android | Signed APKs for arm64-v8a, armeabi-v7a, x86 and x86_64 |
| iOS | Re-signable ARM64 IPA for iOS 15 and later. Users supply their own provisioning through iLoader or a similar tool. |

Use **all** and **Publish** to update the website and app together. The optional GitHub Releases mirror creates the version tag and attaches the packages and checksums after publication. Review the intended revision, licences and notices before distributing a build.

## GitHub environments

Restrict both environments to trusted releases from `main`.

| Environment | Secret names |
| --- | --- |
| `signing` · Certum | `CERTUM_EMAIL`, `CERTUM_OTP` (TOTP seed) |
| `signing` · Apple | `MACOS_CERT_P12_BASE64`, `MACOS_CERT_PASSWORD`, `APPLE_ID`, `APPLE_APP_PASSWORD`, `APPLE_TEAM_ID` |
| `signing` · Android | `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` |
| `stable` · publication | `CLI_UPDATE_SIGNING_KEY`, `WEBSITE_RELEASE_TOKEN` |

Keep the Android keystore consistent across releases. Android checks the package ID, signer and increasing version code. The Apple certificate must be a Developer ID Application identity. No iOS provisioning profile is used in CI.

## Set up Apple signing from Linux

The [Linux helper](../tools/apple-signing.sh) uses Bash, OpenSSL and an authenticated GitHub CLI. Run it from the downloader checkout. The macOS GitHub runners perform signing and notarization. Users sign their own iOS packages.

1. Choose a **new directory on mounted, encrypted storage** outside the repository. Run `bash tools/apple-signing.sh request /path/to/new-directory`. Enter your Apple Account email and save the private key passphrase in a password manager. The helper creates an encrypted RSA key and a certificate request. Keep the key and passphrase private.
2. As the Account Holder of the Apple Developer Program team, open [Certificates](https://developer.apple.com/account/resources/certificates/list) and click **+**. Choose **Developer ID Application** for direct distribution and **G2 Sub-CA** if asked for an intermediary. Upload only `LeakedZone.certSigningRequest` from the directory. Download the issued `.cer` and keep it with the key. Apple limits each team to five [Developer ID Application certificates](https://developer.apple.com/help/account/certificates/create-developer-id-certificates/). Existing certificates for other apps can stay active.
3. At [account.apple.com](https://account.apple.com/), open **Sign-In and Security → App-Specific Passwords** and generate a password for LeakedZone notarization. [Apple requires two-factor authentication](https://support.apple.com/en-us/102654). Keep your normal Apple password out of CI.
4. If the certificate is named `developerID_application.cer` and sits beside `developer-id.key`, run `bash tools/apple-signing.sh configure /path/to/new-directory`. For another name or location, append the full path to the downloaded `.cer` file. Enter the private key passphrase, Apple Account email and app-specific password at the prompts. Check the displayed repository and [Team ID](https://developer.apple.com/help/glossary/team-id/) before confirming.

The helper creates a password-protected PKCS#12 bundle in memory and fills all five Apple secrets. The export password is random and separate from the key passphrase. To repeat setup, use the same encrypted key directory and issued certificate. Run **Build Stable → desktop** with publication disabled to verify Apple's acceptance.

## Update verification

The bundled `downloader/update_root.json` pins the public keys. Keep the offline root private key outside CI. The online key is a base64-encoded raw Ed25519 private key authorized for targets. The project uses a single signed TUF Targets document containing the release identity and every file digest and size. Clients reject expired or rolled-back inventories and stage only the selected platform. Qt Installer Framework reads the verified repository from local storage.

The origin accepts authenticated objects by SHA-256 and switches the current inventory only after all referenced files are present. Versions keep their original URLs. **Renew Stable metadata** re-signs the verified inventory every three days with a 14-day expiry. Monitor scheduled runs and run renewal manually after an outage. A renewal cannot change release content.

## Hosting

Build the [separate website checkout](https://github.com/EchterAlsFake/leakedzone-website) with `python3 build.py` and deploy its `dist/` contents to the static web root. Forward only `/api/releases/stable`, `/repo/stable/release.json`, `/downloads/*` and `/ci/*` to the release service over a private connection. Serve all public requests over HTTPS. Allow uploads up to 2 GiB and preserve byte ranges for downloads.

The service uses `server/leakedzone.service`, the hash-pinned dependencies in `server/requirements.txt`, `server/app.py` and the shared downloader package files `__init__.py`, `version.py`, `release.py` and `update_root.json`. Set `TOKEN_DIGEST` in the protected environment file to the lowercase SHA-256 hex digest of the publication token without a trailing newline. Back up the service state directory. The empty catalog is expected before the first release.
