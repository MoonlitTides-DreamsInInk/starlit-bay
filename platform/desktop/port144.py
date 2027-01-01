"""Generate one private, self-contained native port from the public 1.2.2 SDK."""
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path


SDK = Path(__file__).resolve().parents[1] / 'clients17' / 'native144.mjs'


def source(cmd, *, archived=None):
    """Only the program's fixed local invocation belongs in the private copy."""
    if (not isinstance(cmd, (tuple, list)) or len(cmd) < 3 or
            not all(isinstance(arg, str) and arg and '\0' not in arg for arg in cmd)):
        raise ValueError('Invalid native invocation')
    if archived is None:
        if SDK.resolve(strict=True) != SDK or SDK.stat().st_nlink != 1:
            raise ValueError('Invalid native SDK')
        template = SDK.read_text(encoding='utf-8')
    else:
        # Only called with the authenticated native member of the 1.2.1 ZIP.
        template = archived.replace('\r\n','\n').replace('\r','\n')
    args = json.dumps(cmd, ensure_ascii=True, separators=(',', ':'))
    return (template + '\n// Private installation. Do not share the generated file.\n'
            'export const { listen, diagnostics } = createNativePort(' + args + ');\n')
