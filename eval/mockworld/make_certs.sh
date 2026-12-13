#!/bin/sh
# Mock CA, server and client certificates for the mock portal (test material, not credentials).
set -eu
C="$(cd "$(dirname "$0")" && pwd)/certs"
mkdir -p "$C"
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$C/ca.key" -out "$C/ca.pem" -days 365 -subj "/CN=hrns mock CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -addext "subjectKeyIdentifier=hash" 2>/dev/null
leaf() {  # name subject usage san
  openssl req -newkey rsa:2048 -nodes -keyout "$C/$1.key" -out "$C/$1.csr" -subj "$2" 2>/dev/null
  printf "basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=%s\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n%s" "$3" "$4" > "$C/$1.ext"
  openssl x509 -req -in "$C/$1.csr" -CA "$C/ca.pem" -CAkey "$C/ca.key" -CAcreateserial -out "$C/$1.pem" -days 365 -extfile "$C/$1.ext" 2>/dev/null
  rm -f "$C/$1.csr" "$C/$1.ext"
}
leaf server "/CN=portal.mock.test" serverAuth "subjectAltName=DNS:portal.mock.test,IP:127.0.0.1
"
leaf client "/CN=pipeline client" clientAuth ""
cat "$C/client.pem" "$C/client.key" > "$C/client-bundle.pem"
chmod 600 "$C/ca.key" "$C/server.key" "$C/client.key" "$C/client-bundle.pem"
