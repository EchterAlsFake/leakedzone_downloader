#!/usr/bin/env bash
# Prepare an exportable Developer ID Application identity on Linux.
set +x
set -euo pipefail
umask 077

if [[ $# == 2 && $1 == request ]]; then
    # A fresh directory prevents accidentally replacing a key for a pending CSR.
    mkdir -- "$2"
    cd -- "$2"
    read -rp "Apple Account email for the certificate request: " email
    [[ $email == *@* && $email != */* ]] || exit 1
    openssl req -new -newkey rsa:2048 -sha256 -keyout developer-id.key \
        -subj "/CN=LeakedZone Downloader/emailAddress=$email" \
        -out LeakedZone.certSigningRequest
    openssl req -in LeakedZone.certSigningRequest -verify -noout
    echo "Upload only LeakedZone.certSigningRequest to Apple. Keep developer-id.key and its passphrase private."
    exit 0
fi

if [[ ${1:-} != configure || $# -lt 2 || $# -gt 3 ]]; then
    echo "Usage: $0 request NEW_DIRECTORY | configure DIRECTORY [DOWNLOADED.cer]" >&2
    exit 2
fi

if [[ -z $2 || ! -d $2 ]]; then
    echo "Signing directory missing or empty. Pass the full path to the folder containing developer-id.key." >&2
    exit 1
fi
key="$2/developer-id.key"
certificate=${3:-"$2/developerID_application.cer"}
if [[ ! -f $key || ! -r $key || ! -s $key ]]; then
    printf 'Private key missing, empty or unreadable at %s\n' "$key" >&2
    exit 1
fi
if [[ ! -f $certificate || ! -r $certificate || ! -s $certificate ]]; then
    printf 'Certificate missing, empty or unreadable at %s\n' "$certificate" >&2
    echo "Pass the downloaded .cer file path after the signing directory." >&2
    exit 1
fi
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
cert=$(openssl x509 -inform DER -in "$certificate" -outform PEM)
openssl x509 -checkend 0 -noout <<<"$cert"
subject=$(openssl x509 -noout -subject -nameopt multiline <<<"$cert")
team=$(sed -nE 's/^[[:space:]]*organizationalUnitName[[:space:]]*=[[:space:]]*([A-Z0-9]{10})$/\1/p' <<<"$subject")
if [[ ! $team =~ ^[A-Z0-9]{10}$ || $subject != *"Developer ID Application: "*"($team)"* ]]; then
    echo "Expected a Developer ID Application certificate with a matching Apple team." >&2
    exit 1
fi

# macOS security import needs a compatible PKCS#12 container. Use a fresh,
# random password for the transfer. Keep the encrypted original key for recovery.
password=$(openssl rand -hex 32)
bundle=$(openssl pkcs12 -export -in /dev/stdin -inkey "$key" \
    -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1 \
    -passout fd:3 3<<<"$password" <<<"$cert" | base64 -w0)
[[ -n $bundle ]]
read -rp "Apple Account email for notarization: " account
read -rsp "New Apple app-specific password: " app_password
echo
[[ $account == *@* && -n $app_password ]] || exit 1
read -rp "Set the five Apple secrets for team $team in $repo (signing)? [y/N] " confirm
[[ $confirm == y || $confirm == Y ]] || exit 1
set_secret() {
    printf '%s' "$2" | gh secret set "$1" --repo "$repo" --env signing
}
set_secret MACOS_CERT_P12_BASE64 "$bundle"
set_secret MACOS_CERT_PASSWORD "$password"
set_secret APPLE_TEAM_ID "$team"
set_secret APPLE_ID "$account"
set_secret APPLE_APP_PASSWORD "$app_password"
echo "Apple signing secrets configured. Verify notarization in a desktop build."
