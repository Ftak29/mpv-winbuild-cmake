#!/usr/bin/env python3
# Ensure FFmpeg uses the Windows ROOT store without double-patching.
from pathlib import Path
import sys
import re

p = Path(sys.argv[1]) / 'libavformat/tls_openssl.c'
s = p.read_text(encoding='utf-8')
marker = 'TVEZ Windows ROOT store registered'
uri = 'org.openssl.winstore://'
if marker in s:
    print('TVEZ Windows ROOT store: already patched')
    sys.exit(0)

# Match the upstream default-CA branch, not the explicit CA file branch.
# FFmpeg upstream commit 836436cfb9926fc69606a3772fea8f9941aec06e.
if uri in s:
    pattern = r'(?m)^([ \t]*)if \(!SSL_CTX_load_verify_store\(c->ctx, "org\.openssl\.winstore://"\)\) \{\n([\s\S]*?)^\1\}'
    m = re.search(pattern, s)
    if not m or s.count(uri) != 1:
        sys.exit('TVEZ: unexpected existing Windows ROOT store implementation; review FFmpeg source')
    indent = m.group(1)
    s = s[:m.end()] + ' else {\n' + indent + '    av_log(h, AV_LOG_VERBOSE, "' + marker + '\\n");\n' + indent + '}' + s[m.end():]
    print('TVEZ: upstream Windows ROOT store integration present; added diagnostics')
else:
    pattern = r'(?m)^([ \t]*)if \(!SSL_CTX_set_default_verify_paths\(c->ctx\)\) \{\n([\s\S]*?)^\1\}'
    m = re.search(pattern, s)
    if not m:
        sys.exit('TVEZ: FFmpeg default CA initialization not recognized; review source')
    indent = m.group(1)
    block = '''
#if defined(_WIN32) && !defined(OPENSSL_NO_WINSTORE) && OPENSSL_VERSION_NUMBER >= 0x30200000L
        if (!SSL_CTX_load_verify_store(c->ctx, "org.openssl.winstore://")) {
            av_log(h, AV_LOG_WARNING, "Failure registering the Windows certificate store: %s\\n",
                   openssl_get_error(c));
        } else {
            av_log(h, AV_LOG_VERBOSE, "TVEZ Windows ROOT store registered\\n");
        }
#endif'''
    s = s[:m.end()] + block + s[m.end():]
    print('TVEZ: backported Windows ROOT store integration')

# The build must not silently omit the integration because of OpenSSL flags.
# Insert after the complete include section by using the existing function anchor.
anchor = re.search(r'(?m)^static[^\n]*\bopenssl_init_ca_key_cert\s*\(', s)
if not anchor:
    sys.exit('TVEZ: cannot locate openssl_init_ca_key_cert; review source')
guard = '''#if defined(_WIN32) && (defined(OPENSSL_NO_WINSTORE) || OPENSSL_VERSION_NUMBER < 0x30200000L)
#error "TVEZ requires OpenSSL 3.2+ with Windows ROOT store support"
#endif
#if defined(_WIN32) && OPENSSL_VERSION_NUMBER == 0x30500000L
#error "TVEZ requires OpenSSL 3.5.1 or later when using the 3.5 series"
#endif

'''
s = s[:anchor.start()] + guard + s[anchor.start():]
p.write_text(s, encoding='utf-8')
