# Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors
"""fw/version.h and the stamp of a build, as the tests read them: what every place that shows a label, a name or a version has to say."""
import re
import subprocess
from pathlib import Path

from box import NAME

FW = Path(__file__).resolve().parent.parent / 'fw'


def version():
    """The texts of fw/version.h by their names without FW_, and VERSION put together as the header does."""
    found = re.findall(r'^#define FW_(LABEL|MAKER|MODEL|MAJOR|MINOR|PATCH)\s+(?:"([^"]*)"|(\d+|BOX_NAME))', (FW / 'version.h').read_text(), re.M)
    v = {name: text or number for name, text, number in found}
    assert len(v) == 6 and v['MODEL'] == 'BOX_NAME', v
    v['MODEL'] = NAME                                        # by the box, fw/box.h
    v['VERSION'] = '%s.%s.%s' % (v['MAJOR'], v['MINOR'], v['PATCH'])
    return v


def stamp(build_h):
    """(date, commit) in the build.h of a build folder."""
    return tuple(re.findall(r'^#define FW_(?:DATE|COMMIT)\s+"([^"]*)"', Path(build_h).read_text(), re.M))


def sources():
    """(date, commit) of the sources as they are now, asked from git here: what fw/stamp.sh must have written."""
    def git(*words):
        return subprocess.run(('git', '-C', str(FW)) + words, check=True, capture_output=True, text=True).stdout.strip()
    root = git('rev-parse', '--show-toplevel')
    changed = git('-C', root, 'status', '--porcelain', '--', 'boxes/behringer-sd16/aoip', 'boxes/behringer-sd8/aoip', 'tools/firmware')
    return git('log', '-1', '--format=%cs'), git('log', '-1', '--format=%H')[:7] + ('+' if changed else '')


def build_text(build_h):
    """FW_BUILD of a build: version, date and commit."""
    return ' '.join((version()['VERSION'],) + stamp(build_h))


if __name__ == '__main__':                                   # for a test in another language
    print(version()['VERSION'])
