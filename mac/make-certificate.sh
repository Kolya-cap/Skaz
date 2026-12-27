#!/bin/bash
# Run this once on the Mac that builds Skaz. It makes the certificate that
# mac/build.sh signs with, puts it into your login keychain and saves a
# backup. The key must never get into the repository or to anyone else:
# an app signed with it counts as Skaz and may use the microphone.
set -euo pipefail

name="Skaz self-signed"
backup="$HOME/Skaz-certificate.p12"
if security find-certificate -c "$name" >/dev/null 2>&1; then
    echo "The certificate is already in your keychain. Nothing to do."
    exit
fi

read -rsp "Think of a password for the backup: " password
echo
read -rsp "The same password again: " again
echo
if [ -z "$password" ] || [ "$password" != "$again" ]; then
    echo "The passwords are empty or differ. Please start again."
    exit 1
fi

umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cat >"$work/request" <<END
[req]
distinguished_name = subject
x509_extensions = usage
prompt = no
[subject]
CN = $name
[usage]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
END
openssl=/usr/bin/openssl
"$openssl" req -x509 -newkey rsa:3072 -nodes -days 7300 \
    -config "$work/request" -keyout "$work/key" -out "$work/certificate" \
    2>/dev/null

pack() {
    "$openssl" pkcs12 -export -name "$name" -inkey "$work/key" \
        -in "$work/certificate" -out "$1" -passout env:secret
}
secret=$password pack "$backup"
# The keychain gets a copy with a throwaway password, because this one is
# visible to other programs for a moment.
once=$("$openssl" rand -hex 16)
secret=$once pack "$work/copy.p12"
security import "$work/copy.p12" -P "$once" -T /usr/bin/codesign \
    -k "$HOME/Library/Keychains/login.keychain-db" >/dev/null

echo "Done. Now:"
echo "1. Move $backup and its password to your password manager."
echo "2. Run mac/build.sh. macOS asks once whether codesign may use the key:"
echo "   type your Mac password and click Always Allow."
