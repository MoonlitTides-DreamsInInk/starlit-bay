"""Independent version ordering for first-party business modules only.
Historical 1.3.0 (combined) and 1.4.0 (split) precede the 1.2.2 baseline.
Those exact identifiers are reserved. A third-party utility always uses SemVer.
"""
# SPDX-License-Identifier: MPL-2.0

def module_order(version):
    number = tuple(map(int, version.split('.')))
    historical = number in ((1, 3, 0), (1, 4, 0))
    return (int(number >= (1, 2, 2) and not historical), *number)


def split_module(version):
    return module_order(version) >= module_order('1.4.0')


# The native connector line is independent of the desktop and module series.
NATIVE_RELEASE = '1.2.2'
GENERIC_RELEASE = '1.2.2'
